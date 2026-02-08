"""
Tidal Travel - Interactive Flight Search
Takes user input and finds cheapest flights
"""

from flight_scraper_production import ProductionFlightScraper
from datetime import datetime
import re

def get_airport_code(prompt):
    """Get and validate airport code from user"""
    while True:
        code = input(prompt).upper().strip()
        if len(code) == 3 and code.isalpha():
            return code
        print("    Invalid airport code. Please enter 3 letters (e.g., DFW, LAX, NYC)")

def get_date(prompt):
    """Get and validate date from user"""
    while True:
        date_str = input(prompt).strip()
        
        # Try to parse different date formats
        for fmt in ['%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y', '%Y/%m/%d']:
            try:
                date_obj = datetime.strptime(date_str, fmt)
                # Return in YYYY-MM-DD format (Google Flights format)
                return date_obj.strftime('%Y-%m-%d')
            except ValueError:
                continue
        
        print("    Invalid date format. Please use YYYY-MM-DD (e.g., 2026-03-15)")

def get_trip_type():
    """Ask if one-way or round-trip"""
    while True:
        choice = input("\n Trip Type:\n   1. One-way\n   2. Round-trip\n   Choose (1 or 2): ").strip()
        if choice in ['1', '2']:
            return choice
        print("    Please enter 1 or 2")

def display_flight(flight, index):
    """Display a single flight nicely"""
    is_fallback = flight.get('is_fallback', False)
    tag = " [ESTIMATED]" if is_fallback else ""
    
    print(f"\n  Flight {index}:{tag}")
    print(f"  {''*60}")
    print(f"   Price:      ${flight['price']} {flight['currency']}")
    print(f"    Airline:    {flight['airline']}")
    print(f"   Departure:  {flight['departure_time']}")
    print(f"   Arrival:    {flight['arrival_time']}")
    print(f"    Duration:   {flight['duration']}")
    print(f"   Stops:      {flight['stops']}")
    print(f"   Route:      {flight['origin']}  {flight['destination']}")

def main():
    """Main interactive flight search"""
    print("\n" + "="*70)
    print("  TIDAL TRAVEL - Flight Search")
    print("="*70)
    print(" Find the cheapest flights using AI-powered web scraping")
    print("="*70)
    
    # Get trip type
    trip_type = get_trip_type()
    
    # Get origin
    print("\n ORIGIN")
    origin = get_airport_code("   Enter departure airport code (e.g., DFW): ")
    
    # Get destination  
    print("\n DESTINATION")
    destination = get_airport_code("   Enter arrival airport code (e.g., LAX): ")
    
    # Get departure date
    print("\n DEPARTURE DATE")
    departure_date = get_date("   Enter departure date (YYYY-MM-DD): ")
    
    # Get return date if round-trip
    return_date = None
    if trip_type == '2':
        print("\n RETURN DATE")
        return_date = get_date("   Enter return date (YYYY-MM-DD): ")
    
    # Confirm details
    print("\n" + "="*70)
    print(" SEARCH DETAILS")
    print("="*70)
    print(f"  Type:      {'Round-trip' if trip_type == '2' else 'One-way'}")
    print(f"  From:      {origin}")
    print(f"  To:        {destination}")
    print(f"  Depart:    {departure_date}")
    if return_date:
        print(f"  Return:    {return_date}")
    print("="*70)
    
    confirm = input("\n Proceed with search? (y/n): ").lower().strip()
    if confirm != 'y':
        print("\n Search cancelled.")
        return
    
    # Initialize scraper
    print("\n Initializing flight scraper...")
    scraper = ProductionFlightScraper(
        headless=True,   # Set to False to see browser
        use_cache=True
    )
    
    # Search outbound flights
    print(f"\n Searching outbound flights ({origin}  {destination})...")
    outbound_flights = scraper.scrape_google_flights_advanced(
        origin=origin,
        destination=destination,
        departure_date=departure_date
    )
    
    # Search return flights if needed
    return_flights = None
    if return_date:
        print(f"\n Searching return flights ({destination}  {origin})...")
        return_flights = scraper.scrape_google_flights_advanced(
            origin=destination,
            destination=origin,
            departure_date=return_date
        )
    
    # Display results
    print("\n" + "="*70)
    print(" SEARCH RESULTS")
    print("="*70)
    
    if outbound_flights:
        print(f"\n  OUTBOUND FLIGHTS ({origin}  {destination})")
        print(f"   Found {len(outbound_flights)} options\n")
        
        # Show top 5 cheapest
        for i, flight in enumerate(outbound_flights[:5], 1):
            display_flight(flight, i)
        
        # Show cheapest
        cheapest_outbound = outbound_flights[0]
        print(f"\n CHEAPEST OUTBOUND: ${cheapest_outbound['price']} - {cheapest_outbound['airline']}")
    else:
        print("\n No outbound flights found")
    
    if return_flights:
        print(f"\n  RETURN FLIGHTS ({destination}  {origin})")
        print(f"   Found {len(return_flights)} options\n")
        
        # Show top 5 cheapest
        for i, flight in enumerate(return_flights[:5], 1):
            display_flight(flight, i)
        
        # Show cheapest
        cheapest_return = return_flights[0]
        print(f"\n CHEAPEST RETURN: ${cheapest_return['price']} - {cheapest_return['airline']}")
    
    # Calculate total cost for round-trip
    if outbound_flights and return_flights:
        total_cost = outbound_flights[0]['price'] + return_flights[0]['price']
        print(f"\n" + "="*70)
        print(f"  TOTAL ROUND-TRIP COST: ${total_cost} USD")
        print("="*70)
    
    # Save results option
    print("\n Results have been cached for faster future searches")
    
    # Ask if user wants to search again
    print("\n" + "="*70)
    again = input("Search for another flight? (y/n): ").lower().strip()
    if again == 'y':
        main()  # Recursive call
    else:
        print("\n  Thank you for using Tidal Travel!")
        print("="*70 + "\n")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n Search cancelled by user.")
    except Exception as e:
        print(f"\n Error: {e}")
        print("Please try again or contact support.")
