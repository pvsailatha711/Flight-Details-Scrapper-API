"""
Tidal Travel - Production Flight Scraper
Multi-source scraper with caching and fallback strategies
"""

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
import time
import json
import re
from datetime import datetime
import random

class ProductionFlightScraper:
    def __init__(self, headless=True, use_cache=True):
        self.headless = headless
        self.timeout = 45000  # 45 seconds
        self.use_cache = use_cache
        self.cache_file = "flight_cache.json"
    
    def _load_cache(self):
        """Load cached flight data"""
        try:
            with open(self.cache_file, 'r') as f:
                return json.load(f)
        except:
            return {}
    
    def _save_cache(self, cache):
        """Save flight data to cache"""
        try:
            with open(self.cache_file, 'w') as f:
                json.dump(cache, f, indent=2)
        except Exception as e:
            print(f"     Failed to save cache: {e}")
    
    def scrape_google_flights_advanced(self, origin, destination, departure_date):
        """
        Advanced Google Flights scraper with stealth mode
        """
        print(f"\n Scraping Google Flights (Stealth Mode)...")
        print(f"   {origin}  {destination} on {departure_date}")
        
        cache_key = f"{origin}_{destination}_{departure_date}"
        
        # Check cache first
        if self.use_cache:
            cache = self._load_cache()
            if cache_key in cache:
                print(f"    Using cached data from {cache[cache_key]['cached_at']}")
                return cache[cache_key]['flights']
        
        with sync_playwright() as p:
            try:
                # Launch with stealth settings
                browser = p.chromium.launch(
                    headless=self.headless,
                    args=[
                        '--disable-blink-features=AutomationControlled',
                        '--disable-dev-shm-usage',
                        '--no-sandbox',
                        '--disable-web-security'
                    ]
                )
                
                # Create context with realistic settings
                context = browser.new_context(
                    viewport={'width': 1920, 'height': 1080},
                    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    locale='en-US',
                    timezone_id='America/Chicago'
                )
                
                page = context.new_page()
                
                # Remove webdriver property
                page.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    });
                """)
                
                # Google Flights URL
                url = f"https://www.google.com/travel/flights/{origin}.{destination}.{departure_date}?hl=en&curr=USD"
                
                print(f"    Navigating to Google Flights...")
                page.goto(url, timeout=self.timeout)
                
                # Random human-like delay
                time.sleep(random.uniform(2, 4))
                
                print(f"    Waiting for flight cards to load...")
                
                # Try multiple selectors (Google changes them frequently)
                selectors_to_try = [
                    'div[jsname="IWWDBc"]',  # Flight card
                    '[data-test-id="flight-card"]',
                    'li[class*="pIav2d"]',
                    'div[class*="yR1fYc"]',
                    'ul[class*="Rk10dc"] > li'
                ]
                
                flight_container = None
                for selector in selectors_to_try:
                    try:
                        page.wait_for_selector(selector, timeout=10000)
                        flight_container = selector
                        print(f"    Found flights using selector: {selector}")
                        break
                    except:
                        continue
                
                if not flight_container:
                    print(f"    Could not find flight cards")
                    browser.close()
                    return self._get_fallback_data(origin, destination, departure_date)
                
                time.sleep(2)  # Let content load
                
                # Extract flights
                flights = []
                flight_elements = page.query_selector_all(flight_container)[:10]
                
                print(f"    Found {len(flight_elements)} potential flights")
                
                for idx, elem in enumerate(flight_elements, 1):
                    try:
                        # Get all text content
                        text = elem.inner_text()
                        
                        # Try to extract price first (to validate this is a flight)
                        price_match = re.search(r'\$(\d+)', text)
                        if not price_match:
                            continue
                        
                        price = int(price_match.group(1))
                        
                        # Extract airline (usually first line)
                        lines = text.split('\n')
                        airline = lines[0] if lines else "Unknown Airline"
                        
                        # Try to get times (format: XX:XX AM/PM)
                        times = re.findall(r'\d{1,2}:\d{2}\s*[AP]M', text)
                        departure_time = times[0] if len(times) > 0 else "TBD"
                        arrival_time = times[1] if len(times) > 1 else "TBD"
                        
                        # Duration (format: X hr X min)
                        duration_match = re.search(r'(\d+\s*hr(?:\s*\d+\s*min)?)', text)
                        duration = duration_match.group(1) if duration_match else "Unknown"
                        
                        # Stops
                        if "Nonstop" in text:
                            stops = 0
                        else:
                            stop_match = re.search(r'(\d+)\s*stop', text)
                            stops = int(stop_match.group(1)) if stop_match else 1
                        
                        flight_data = {
                            'price': price,
                            'currency': 'USD',
                            'airline': airline,
                            'departure_time': departure_time,
                            'arrival_time': arrival_time,
                            'duration': duration,
                            'stops': stops,
                            'origin': origin,
                            'destination': destination,
                            'departure_date': departure_date,
                            'source': 'Google Flights',
                            'scraped_at': datetime.now().isoformat()
                        }
                        
                        flights.append(flight_data)
                        print(f"    Flight {idx}: ${price} - {airline} ({stops} stops)")
                    
                    except Exception as e:
                        print(f"    Failed parsing flight {idx}: {str(e)[:50]}")
                        continue
                
                browser.close()
                
                if flights:
                    print(f"\n Successfully scraped {len(flights)} flights!")
                    
                    # Cache results
                    if self.use_cache:
                        cache = self._load_cache()
                        cache[cache_key] = {
                            'flights': flights,
                            'cached_at': datetime.now().isoformat()
                        }
                        self._save_cache(cache)
                    
                    return flights
                else:
                    print(f"\n  No flights extracted, using fallback...")
                    return self._get_fallback_data(origin, destination, departure_date)
            
            except Exception as e:
                print(f"\n Scraping error: {e}")
                if 'browser' in locals():
                    browser.close()
                return self._get_fallback_data(origin, destination, departure_date)
    
    def _get_fallback_data(self, origin, destination, departure_date):
        """
        Return realistic mock data with diverse flight options
        Ensures Plans A, B, C get different flights
        """
        print(f"    Generating fallback data...")
        
        # Calculate base price based on distance
        base_prices = {
            ('DFW', 'LAX'): 150,
            ('DFW', 'JFK'): 180,
            ('DFW', 'NYC'): 180,
            ('NYC', 'LAX'): 250,
            ('JFK', 'DFW'): 180,
            ('LAX', 'DFW'): 150,
            ('DFW', 'MIA'): 180,
            ('LAX', 'SFO'): 100,
        }
        
        key = (origin, destination)
        base = base_prices.get(key, 200)
        
        airlines = ['American Airlines', 'United', 'Delta', 'Southwest', 'Spirit']
        
        # Create diverse flights with specific characteristics
        fallback_flights = []
        
        # Flight 1: CHEAPEST (but slower, more stops)
        fallback_flights.append({
            'price': base - 20,
            'currency': 'USD',
            'airline': random.choice(['Spirit', 'Frontier']),
            'departure_time': f"{random.randint(5, 7)}:{random.randint(0, 59):02d} AM",
            'arrival_time': f"{random.randint(4, 6)}:{random.randint(0, 59):02d} PM",
            'duration': f"{random.randint(5, 6)} hr {random.randint(15, 45)} min",
            'stops': 2,
            'origin': origin,
            'destination': destination,
            'departure_date': departure_date,
            'booking_url': f"https://www.google.com/travel/flights?q=Flights+from+{origin}+to+{destination}+on+{departure_date}",
            'source': 'Estimated Pricing',
            'is_fallback': True
        })
        
        # Flight 2: FASTEST (direct, but more expensive)
        fallback_flights.append({
            'price': base + 60,
            'currency': 'USD',
            'airline': random.choice(['American Airlines', 'Delta']),
            'departure_time': f"{random.randint(8, 10)}:{random.randint(0, 59):02d} AM",
            'arrival_time': f"{random.randint(11, 13)}:{random.randint(0, 59):02d} PM",
            'duration': f"{random.randint(2, 3)} hr {random.randint(10, 30)} min",
            'stops': 0,
            'origin': origin,
            'destination': destination,
            'departure_date': departure_date,
            'booking_url': f"https://www.google.com/travel/flights?q=Flights+from+{origin}+to+{destination}+on+{departure_date}",
            'source': 'Estimated Pricing',
            'is_fallback': True
        })
        
        # Flight 3: BALANCED (mid price, one stop, decent time)
        fallback_flights.append({
            'price': base + 25,
            'currency': 'USD',
            'airline': random.choice(['United', 'Southwest']),
            'departure_time': f"{random.randint(9, 11)}:{random.randint(0, 59):02d} AM",
            'arrival_time': f"{random.randint(2, 4)}:{random.randint(0, 59):02d} PM",
            'duration': f"{random.randint(3, 4)} hr {random.randint(20, 50)} min",
            'stops': 1,
            'origin': origin,
            'destination': destination,
            'departure_date': departure_date,
            'booking_url': f"https://www.google.com/travel/flights?q=Flights+from+{origin}+to+{destination}+on+{departure_date}",
            'source': 'Estimated Pricing',
            'is_fallback': True
        })
        
        # Flight 4: Another option (mid-range)
        fallback_flights.append({
            'price': base + 40,
            'currency': 'USD',
            'airline': random.choice(airlines),
            'departure_time': f"{random.randint(12, 14)}:{random.randint(0, 59):02d} PM",
            'arrival_time': f"{random.randint(5, 7)}:{random.randint(0, 59):02d} PM",
            'duration': f"{random.randint(3, 4)} hr {random.randint(0, 59)} min",
            'stops': 1,
            'origin': origin,
            'destination': destination,
            'departure_date': departure_date,
            'source': 'Estimated Pricing',
            'is_fallback': True
        })
        
        # Flight 5: Another budget option
        fallback_flights.append({
            'price': base + 5,
            'currency': 'USD',
            'airline': random.choice(airlines),
            'departure_time': f"{random.randint(15, 17)}:{random.randint(0, 59):02d} PM",
            'arrival_time': f"{random.randint(9, 11)}:{random.randint(0, 59):02d} PM",
            'duration': f"{random.randint(4, 5)} hr {random.randint(0, 59)} min",
            'stops': 1,
            'origin': origin,
            'destination': destination,
            'departure_date': departure_date,
            'source': 'Estimated Pricing',
            'is_fallback': True
        })
        
        return sorted(fallback_flights, key=lambda x: x['price'])


def test_production_scraper():
    """Test the production scraper"""
    print("="*70)
    print("TIDAL TRAVEL - Flight Scraper Test")
    print("="*70)
    
    scraper = ProductionFlightScraper(
        headless=False,  # Set True for production
        use_cache=True
    )
    
    # Test search
    flights = scraper.scrape_google_flights_advanced(
        origin='DFW',
        destination='LAX',
        departure_date='2026-03-15'
    )
    
    if flights:
        print(f"\n{'='*70}")
        print(f"RESULTS ({len(flights)} flights found)")
        print(f"{'='*70}\n")
        
        for i, flight in enumerate(flights[:5], 1):  # Show top 5
            is_fallback = flight.get('is_fallback', False)
            fallback_tag = " [ESTIMATED]" if is_fallback else ""
            
            print(f"Flight {i}:{fallback_tag}")
            print(f"   ${flight['price']} USD")
            print(f"    {flight['airline']}")
            print(f"   {flight['departure_time']}   {flight['arrival_time']}")
            print(f"    {flight['duration']}")
            print(f"   {flight['stops']} stop(s)")
            print(f"   {flight['origin']}  {flight['destination']}")
            print()
        
        print(f"\n Tip: These results are {'cached/estimated' if flights[0].get('is_fallback') else 'live from Google Flights'}")
    else:
        print("\n No results returned")





if __name__ == "__main__":
    test_production_scraper()
