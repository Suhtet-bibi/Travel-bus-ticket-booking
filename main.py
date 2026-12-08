import sqlite3
import database


def prompt_int(message):
    while True:
        try:
            raw = input(message).strip()
            return int(raw)
        except ValueError:
            print("Invalid number. Please enter a whole number.")
        except (KeyboardInterrupt, EOFError):
            print("\nInput cancelled.")
            return None


def safe_input(message):
    try:
        return input(message).strip()
    except (KeyboardInterrupt, EOFError):
        print("\nInput cancelled.")
        return None


def _print_bookings(bookings):
    for b in bookings:
        b_id, name, dest, bus, qty, seats, total, status = b
        print(
            f"ID [{b_id}] | {name} | {dest} ({bus}) | Qty: {qty} | "
            f"Seats: {seats} | Total: {total} MMK | Status: {status}"
        )

def book_ticket_flow():
    try:
        destinations = database.get_destinations()
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error loading destinations: {err}")
        return

    if not destinations:
        print("No destinations available.")
        return

    print("\n--- Step 1: Select Destination ---")
    for idx, (dest, min_p, max_p) in enumerate(destinations, start=1):
        price_info = f"{min_p} MMK" if min_p == max_p else f"{min_p} - {max_p} MMK"
        print(f"[{idx}] {dest} (Price range: {price_info})")

    dest_choice = prompt_int("Choose destination number: ")
    if dest_choice is None:
        return
    if dest_choice < 1 or dest_choice > len(destinations):
        print("Invalid destination choice.")
        return

    selected_destination = destinations[dest_choice - 1][0]

    try:
        buses = database.get_buses_by_destination(selected_destination)
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error loading buses: {err}")
        return

    if not buses:
        print(f"No buses available for {selected_destination}.")
        return

    print(f"\n--- Step 2: Select Express Bus ({selected_destination}) ---")
    for idx, (route_id, dest, bus_name, price, seats) in enumerate(buses, start=1):
        status = f"Available seats: {seats}" if seats > 0 else "Sold Out"
        print(f"[{idx}] {bus_name} | Price: {price} MMK / ticket | {status}")

    bus_choice = prompt_int("Choose express bus number: ")
    if bus_choice is None:
        return
    if bus_choice < 1 or bus_choice > len(buses):
        print("Invalid bus choice.")
        return

    selected_route = buses[bus_choice - 1]
    route_id, destination, bus_name, unit_price, available_seats = selected_route

    if available_seats <= 0:
        print(f"Sorry, {bus_name} for {destination} has no seats available.")
        return

    print(f"\n--- Step 3: Ticket Quantity (Price: {unit_price} MMK each) ---")
    qty = prompt_int(f"How many tickets do you want? (Max {available_seats}): ")
    if qty is None:
        return
    if qty <= 0:
        print("Ticket quantity must be at least 1.")
        return
    if qty > available_seats:
        print(f"Only {available_seats} seat(s) available.")
        return

    try:
        taken_seats = set(database.get_booked_seats_for_route(route_id) or [])
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error checking taken seats: {err}")
        return

    if taken_seats:
        print(f"\nAlready taken seats: {', '.join(sorted(taken_seats))}")

    print(f"\n--- Step 4: Select {qty} Seat Number(s) ---")
    chosen_seats = []
    for i in range(1, qty + 1):
        while True:
            seat = safe_input(f"Enter seat #{i} (e.g., A1, B2): ")
            if seat is None:
                return
            seat = seat.upper()
            if not seat:
                print("Seat number cannot be empty.")
                continue
            if not seat.isalnum():
                print("Seat number must contain only letters and numbers (e.g., A1).")
                continue
            if seat in taken_seats:
                print(f"Seat {seat} is already taken. Choose another seat.")
                continue
            if seat in chosen_seats:
                print(f"You already selected seat {seat}. Choose another seat.")
                continue
            chosen_seats.append(seat)
            break

    passenger_name = safe_input("\nEnter passenger name: ")
    if passenger_name is None:
        return
    if not passenger_name:
        print("Passenger name is required.")
        return

    total_price = unit_price * qty

    print("\n" + "=" * 45)
    print("           BOOKING SUMMARY")
    print("=" * 45)
    print(f"Passenger     : {passenger_name}")
    print(f"Destination   : {destination}")
    print(f"Express Bus   : {bus_name}")
    print(f"Ticket Price  : {unit_price} MMK")
    print(f"Quantity      : {qty}")
    print(f"Seats         : {', '.join(chosen_seats)}")
    print(f"Total Price   : {total_price} MMK")
    print("=" * 45)

    confirm = safe_input("Confirm booking? (y/n): ")
    if confirm is None:
        return
    if confirm.lower() != "y":
        print("Booking cancelled before confirmation.")
        return

    try:
        booking_id = database.create_booking(
            passenger_name, route_id, qty, chosen_seats, total_price
        )
    except (ValueError, RuntimeError, sqlite3.Error) as err:
        print(f"Could not complete booking: {err}")
        return

    print("\n" + "=" * 45)
    print("       BOOKING CONFIRMED")
    print("=" * 45)
    print(f"Booking ID    : #{booking_id}")
    print(f"Passenger     : {passenger_name}")
    print(f"Destination   : {destination}")
    print(f"Express Bus   : {bus_name}")
    print(f"Tickets       : {qty} ({', '.join(chosen_seats)})")
    print(f"Total Price   : {total_price} MMK")
    print("=" * 45)


def view_bookings_flow():
    try:
        bookings = database.get_all_bookings()
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error loading bookings: {err}")
        return

    print("\n--- Saved Bookings ---")
    if not bookings:
        print("No bookings yet.")
        return
    _print_bookings(bookings)


def update_booking_flow():
    try:
        bookings = database.get_all_bookings()
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error loading bookings: {err}")
        return

    if not bookings:
        print("\nNo bookings to update.")
        return

    print("\n--- Update Booking Passenger Name ---")
    _print_bookings(bookings)

    booking_id = prompt_int("\nEnter Booking ID to update: ")
    if booking_id is None:
        return
    if booking_id <= 0:
        print("Booking ID must be a positive number.")
        return

    new_name = safe_input("Enter new passenger name: ")
    if new_name is None:
        return
    if not new_name:
        print("Passenger name cannot be empty.")
        return

    try:
        result = database.update_booking_passenger(booking_id, new_name)
    except (ValueError, RuntimeError, sqlite3.Error) as err:
        print(f"Could not update booking: {err}")
        return

    if result == "NOT_FOUND":
        print("Booking ID not found.")
    else:
        print("Passenger name updated.")


def cancel_booking_flow():
    try:
        bookings = database.get_all_bookings()
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error loading bookings: {err}")
        return

    if not bookings:
        print("\nNo bookings found.")
        return

    print("\n--- Current Bookings ---")
    _print_bookings(bookings)

    booking_id = prompt_int("\nEnter Booking ID to cancel: ")
    if booking_id is None:
        return
    if booking_id <= 0:
        print("Booking ID must be a positive number.")
        return

    try:
        result = database.cancel_booking(booking_id)
    except (ValueError, RuntimeError, sqlite3.Error) as err:
        print(f"Could not cancel booking: {err}")
        return

    if result == "NOT_FOUND":
        print("Booking ID not found.")
    elif result == "ALREADY_CANCELLED":
        print("This booking is already cancelled.")
    else:
        print("\nBooking has been cancelled.")


def delete_booking_flow():
    try:
        bookings = database.get_all_bookings()
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error loading bookings: {err}")
        return

    if not bookings:
        print("\nNo bookings to delete.")
        return

    print("\n--- Delete Booking Permanently ---")
    _print_bookings(bookings)

    booking_id = prompt_int("\nEnter Booking ID to delete: ")
    if booking_id is None:
        return
    if booking_id <= 0:
        print("Booking ID must be a positive number.")
        return

    confirm = safe_input(f"Permanently delete booking #{booking_id}? (y/n): ")
    if confirm is None or confirm.lower() != "y":
        print("Deletion cancelled.")
        return

    try:
        result = database.delete_booking(booking_id)
    except (ValueError, RuntimeError, sqlite3.Error) as err:
        print(f"Could not delete booking: {err}")
        return

    if result == "NOT_FOUND":
        print("Booking ID not found.")
    else:
        print("Booking deleted.")


def _show_routes_for_selection():
    destinations = database.get_destinations()
    if not destinations:
        print("No routes available.")
        return []

    all_routes = []
    print("\n--- Available Routes ---")
    for dest, _, _ in destinations:
        for route in database.get_buses_by_destination(dest):
            route_id, destination, bus_name, price, seats = route
            all_routes.append(route)
            print(
                f"Route ID [{route_id}] | {destination} | {bus_name} | "
                f"Price: {price} MMK | Available Seats: {seats}"
            )
    return all_routes


def update_route_flow():
    try:
        routes = _show_routes_for_selection()
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error loading routes: {err}")
        return

    if not routes:
        return

    route_id = prompt_int("\nEnter Route ID to update: ")
    if route_id is None:
        return
    if route_id <= 0:
        print("Route ID must be a positive number.")
        return

    try:
        existing = database.get_route_by_id(route_id)
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error looking up route: {err}")
        return

    if not existing:
        print("Route ID not found.")
        return

    new_price = prompt_int("Enter new ticket price (MMK): ")
    if new_price is None:
        return

    new_seats = prompt_int("Enter new available seats count: ")
    if new_seats is None:
        return

    try:
        result = database.update_route(route_id, new_price, new_seats)
    except (ValueError, RuntimeError, sqlite3.Error) as err:
        print(f"Could not update route: {err}")
        return

    if result == "NOT_FOUND":
        print("Route ID not found.")
    else:
        print("Route updated.")


def delete_route_flow():
    try:
        routes = _show_routes_for_selection()
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Error loading routes: {err}")
        return

    if not routes:
        return

    route_id = prompt_int("\nEnter Route ID to delete: ")
    if route_id is None:
        return
    if route_id <= 0:
        print("Route ID must be a positive number.")
        return

    confirm = safe_input(f"Delete route #{route_id}? (y/n): ")
    if confirm is None or confirm.lower() != "y":
        print("Route deletion cancelled.")
        return

    try:
        result = database.delete_route(route_id)
    except (ValueError, RuntimeError, sqlite3.Error) as err:
        print(f"Could not delete route: {err}")
        return

    if result == "NOT_FOUND":
        print("Route ID not found.")
    else:
        print("Route deleted.")


def main():
    try:
        database.setup_database()
    except (sqlite3.Error, RuntimeError) as err:
        print(f"Failed to initialize database: {err}")
        return

    while True:
        print("\n=== Travel Ticket Booking System ===")
        print("1. Book Ticket")
        print("2. View Bookings")
        print("3. Update Booking Name")
        print("4. Cancel Booking")
        print("5. Delete Booking")
        print("6. Update Route Price & Seats")
        print("7. Delete Route")
        print("8. Exit")

        choice = safe_input("Select option: ")
        if choice is None:
            print("Exiting system.")
            break

        if choice == "1":
            book_ticket_flow()
        elif choice == "2":
            view_bookings_flow()
        elif choice == "3":
            update_booking_flow()
        elif choice == "4":
            cancel_booking_flow()
        elif choice == "5":
            delete_booking_flow()
        elif choice == "6":
            update_route_flow()
        elif choice == "7":
            delete_route_flow()
        elif choice == "8":
            print("Goodbye.")
            break
        else:
            print("Invalid option.")


if __name__ == "__main__":
    main()