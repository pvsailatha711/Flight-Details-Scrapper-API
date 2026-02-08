"""
Tidal Travel - FastAPI Backend
RESTful API for travel planning with AI-powered flight search
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import uvicorn
import asyncio
from concurrent.futures import ThreadPoolExecutor

# Import our scraper
from flight_scraper_production import ProductionFlightScraper

app = FastAPI(
    title="Tidal Travel API",
    description="AI-Powered Accessible Travel Planning",
    version="1.0.0"
)

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize scraper
flight_scraper = ProductionFlightScraper(headless=True, use_cache=True)

# Pydantic models
class FlightSearchRequest(BaseModel):
    origin: str
    destination: str
    departure_date: str  # YYYY-MM-DD
    return_date: Optional[str] = None
    adults: int = 1
    currency: str = "USD"  # Default to USD, but user can specify

class FlightResponse(BaseModel):
    price: int
    currency: str
    airline: str
    departure_time: str
    arrival_time: str
    duration: str
    stops: int
    origin: str
    destination: str
    source: str

@app.get("/")
def root():
    """API info endpoint"""
    return {
        "name": "Tidal Travel API",
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "/flights/search": "Search for flights",
            "/health": "Health check"
        }
    }

@app.get("/health")
def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "scraper": "ready"
    }

def parse_duration(duration_str):
    """Convert duration string like '3 hr 15 min' to total minutes"""
    try:
        hours = 0
        minutes = 0
        if 'hr' in duration_str:
            parts = duration_str.split('hr')
            hours = int(parts[0].strip())
            if 'min' in parts[1]:
                minutes = int(parts[1].replace('min', '').strip())
        elif 'min' in duration_str:
            minutes = int(duration_str.replace('min', '').strip())
        return hours * 60 + minutes
    except:
        return 999999

def compact_flight(flight):
    """Return only essential flight info"""
    return {
        "price": flight["price"],
        "currency": flight.get("currency", "USD"),
        "airline": flight.get("airline", ""),
        "duration": flight["duration"],
        "stops": flight["stops"],
        "departure_time": flight["departure_time"],
        "arrival_time": flight["arrival_time"]
    }

def select_plan_flights(flights):
    """
    Select flights for Plans A, B, C
    - Plan A: Cheapest
    - Plan B: Fastest
    - Plan C: Best balanced (different from A and B)
    """
    if not flights:
        return None
    
    # Plan A: Cheapest
    plan_a = flights[0]
    
    # Plan B: Fastest
    flights_with_duration = []
    for flight in flights:
        duration_minutes = parse_duration(flight.get('duration', '999 hr'))
        flights_with_duration.append((flight, duration_minutes))
    
    fastest = min(flights_with_duration, key=lambda x: x[1])
    plan_b = fastest[0]
    
    # Plan C: Best balanced (must be different from A and B)
    plan_c = None
    if len(flights) > 2:
        prices = [f['price'] for f in flights]
        durations = [parse_duration(f.get('duration', '999 hr')) for f in flights]
        
        min_price, max_price = min(prices), max(prices)
        min_dur, max_dur = min(durations), max(durations)
        
        best_score = float('inf')
        
        for i, flight in enumerate(flights):
            # Skip if this is Plan A or Plan B
            if flight == plan_a or flight == plan_b:
                continue
                
            price_score = (prices[i] - min_price) / (max_price - min_price + 1)
            dur_score = (durations[i] - min_dur) / (max_dur - min_dur + 1)
            score = (price_score + dur_score) / 2
            
            if score < best_score:
                best_score = score
                plan_c = flight
    
    # Fallback if no unique Plan C found
    if plan_c is None:
        # Try to find any flight that's not A or B
        for flight in flights:
            if flight != plan_a and flight != plan_b:
                plan_c = flight
                break
        # If still None, use the middle flight
        if plan_c is None:
            plan_c = flights[len(flights) // 2] if len(flights) > 1 else plan_a
    
    return {
        "plan_a": {
            "name": "Budget",
            "flight": compact_flight(plan_a)
        },
        "plan_b": {
            "name": "Fast",
            "flight": compact_flight(plan_b)
        },
        "plan_c": {
            "name": "Balanced",
            "flight": compact_flight(plan_c)
        }
    }

@app.post("/flights/search")
async def search_flights(request: FlightSearchRequest):
    """Search for flights and return options for Plans A, B, C"""
    try:
        trip_type = "round-trip" if request.return_date else "one-way"
        
        loop = asyncio.get_event_loop()
        
        # Scrape outbound flights
        outbound_flights = await loop.run_in_executor(
            None,
            lambda: flight_scraper.scrape_google_flights_advanced(
                origin=request.origin,
                destination=request.destination,
                departure_date=request.departure_date
            )
        )
        
        if not outbound_flights:
            raise HTTPException(status_code=404, detail="No flights found")
        
        outbound_plans = select_plan_flights(outbound_flights)
        
        response_data = {
            "success": True,
            "trip_type": trip_type,
            "origin": request.origin,
            "destination": request.destination,
            "currency": request.currency,
            "outbound": outbound_plans
        }
        
        # If round-trip, search return flights
        if request.return_date:
            return_flights = await loop.run_in_executor(
                None,
                lambda: flight_scraper.scrape_google_flights_advanced(
                    origin=request.destination,
                    destination=request.origin,
                    departure_date=request.return_date
                )
            )
            
            if return_flights:
                return_plans = select_plan_flights(return_flights)
                response_data["return"] = return_plans
                
                response_data["totals"] = {
                    "plan_a": outbound_plans["plan_a"]["flight"]["price"] + return_plans["plan_a"]["flight"]["price"],
                    "plan_b": outbound_plans["plan_b"]["flight"]["price"] + return_plans["plan_b"]["flight"]["price"],
                    "plan_c": outbound_plans["plan_c"]["flight"]["price"] + return_plans["plan_c"]["flight"]["price"]
                }
        
        return response_data
    
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/flights/popular-routes")
def get_popular_routes():
    """Get list of popular routes"""
    return {
        "routes": [
            {"origin": "DFW", "destination": "LAX", "name": "Dallas to Los Angeles"},
            {"origin": "DFW", "destination": "NYC", "name": "Dallas to New York"},
            {"origin": "LAX", "destination": "SFO", "name": "Los Angeles to San Francisco"},
            {"origin": "NYC", "destination": "MIA", "name": "New York to Miami"},
            {"origin": "DFW", "destination": "CHI", "name": "Dallas to Chicago"},
        ]
    }

if __name__ == "__main__":
    print("\n" + "="*70)
    print(" TIDAL TRAVEL API SERVER")
    print("="*70)
    print(" Starting server on http://localhost:8000")
    print(" API Docs: http://localhost:8000/docs")
    print(" Health Check: http://localhost:8000/health")
    print("="*70 + "\n")
    
    uvicorn.run(app, host="0.0.0.0", port=8000)