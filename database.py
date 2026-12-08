import sqlite3

DB_NAME = "travel_booking_v2.db"


def connect_db():
    conn = sqlite3.connect(DB_NAME, timeout=10.0)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _parse_seats(seats_str):
    taken = set()
    for s in (seats_str or "").split(","):
        s = s.strip().upper()
        if s:
            taken.add(s)
    return taken


def setup_database():
    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS routes (
            route_id INTEGER PRIMARY KEY AUTOINCREMENT,
            destination TEXT NOT NULL,
            bus_name TEXT NOT NULL,
            price INTEGER NOT NULL CHECK (price >= 0),
            available_seats INTEGER NOT NULL CHECK (available_seats >= 0)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
            passenger_name TEXT NOT NULL,
            route_id INTEGER NOT NULL,
            ticket_qty INTEGER NOT NULL CHECK (ticket_qty > 0),
            seat_numbers TEXT NOT NULL,
            total_price INTEGER NOT NULL CHECK (total_price >= 0),
            status TEXT NOT NULL DEFAULT 'CONFIRMED',
            FOREIGN KEY (route_id) REFERENCES routes (route_id)
        )
        """)

        cursor.execute("SELECT COUNT(*) FROM routes")
        if cursor.fetchone()[0] == 0:
            sample_routes = [
                ("Yangon - Mandalay", "JJ Express", 32000, 20),
                ("Yangon - Mandalay", "Mandalar Minn", 26000, 20),
                ("Yangon - Bagan", "JJ Express", 30000, 15),
                ("Yangon - Bagan", "Shwe Mandalar", 24000, 15),
                ("Yangon - Taunggyi", "Mandalar Minn", 35000, 15),
                ("Yangon - Taunggyi", "Elite Express", 40000, 15),
            ]
            cursor.executemany(
                """
                INSERT INTO routes (destination, bus_name, price, available_seats)
                VALUES (?, ?, ?, ?)
                """,
                sample_routes,
            )

        conn.commit()
    except sqlite3.Error as err:
        if conn:
            conn.rollback()
        raise RuntimeError(f"Database setup failed: {err}") from err
    finally:
        if conn:
            conn.close()


def get_destinations():
    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("""
        SELECT destination, MIN(price), MAX(price)
        FROM routes
        GROUP BY destination
        ORDER BY MIN(route_id)
        """)
        return cursor.fetchall()
    except sqlite3.Error as err:
        raise RuntimeError(f"Failed to fetch destinations: {err}") from err
    finally:
        if conn:
            conn.close()


def get_buses_by_destination(destination):
    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT route_id, destination, bus_name, price, available_seats
            FROM routes
            WHERE destination = ?
            ORDER BY route_id
            """,
            (destination,),
        )
        return cursor.fetchall()
    except sqlite3.Error as err:
        raise RuntimeError(f"Failed to fetch buses for '{destination}': {err}") from err
    finally:
        if conn:
            conn.close()


def get_route_by_id(route_id):
    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM routes WHERE route_id = ?", (route_id,))
        return cursor.fetchone()
    except sqlite3.Error as err:
        raise RuntimeError(f"Failed to fetch route {route_id}: {err}") from err
    finally:
        if conn:
            conn.close()


def get_booked_seats_for_route(route_id):
    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT seat_numbers
            FROM bookings
            WHERE route_id = ? AND status = 'CONFIRMED'
            """,
            (route_id,),
        )
        rows = cursor.fetchall()

        taken = set()
        for (seats_str,) in rows:
            taken.update(_parse_seats(seats_str))
        return taken
    except sqlite3.Error as err:
        raise RuntimeError(f"Failed to fetch booked seats for route {route_id}: {err}") from err
    finally:
        if conn:
            conn.close()


def create_booking(passenger_name, route_id, ticket_qty, seat_list, total_price):
    if not passenger_name or not passenger_name.strip():
        raise ValueError("Passenger name cannot be empty.")
    if ticket_qty <= 0:
        raise ValueError("Ticket quantity must be greater than zero.")
    if not seat_list or len(seat_list) != ticket_qty:
        raise ValueError("Seat count must match ticket quantity.")

    normalized_seats = [s.strip().upper() for s in seat_list if s and s.strip()]
    if len(normalized_seats) != ticket_qty or len(set(normalized_seats)) != ticket_qty:
        raise ValueError("Duplicate or invalid seat numbers provided.")

    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE;")

        cursor.execute(
            "SELECT available_seats FROM routes WHERE route_id = ?",
            (route_id,),
        )
        route_row = cursor.fetchone()
        if not route_row:
            raise ValueError(f"Route {route_id} does not exist.")

        available_seats = route_row[0]
        if ticket_qty > available_seats:
            raise ValueError(
                f"Only {available_seats} seat(s) available on route {route_id}."
            )

        cursor.execute(
            """
            SELECT seat_numbers
            FROM bookings
            WHERE route_id = ? AND status = 'CONFIRMED'
            """,
            (route_id,),
        )
        already_taken = set()
        for (seats_str,) in cursor.fetchall():
            already_taken.update(_parse_seats(seats_str))

        conflicts = [s for s in normalized_seats if s in already_taken]
        if conflicts:
            raise ValueError(f"Seat(s) already booked: {', '.join(sorted(conflicts))}")

        seats_text = ", ".join(normalized_seats)
        cursor.execute(
            """
            INSERT INTO bookings (
                passenger_name, route_id, ticket_qty, seat_numbers, total_price, status
            )
            VALUES (?, ?, ?, ?, ?, 'CONFIRMED')
            """,
            (passenger_name.strip(), route_id, ticket_qty, seats_text, total_price),
        )
        booking_id = cursor.lastrowid

        cursor.execute(
            """
            UPDATE routes
            SET available_seats = available_seats - ?
            WHERE route_id = ? AND available_seats >= ?
            """,
            (ticket_qty, route_id, ticket_qty),
        )
        if cursor.rowcount == 0:
            raise ValueError("Insufficient seats remaining to complete booking.")

        conn.commit()
        return booking_id
    except sqlite3.IntegrityError as err:
        if conn:
            conn.rollback()
        raise ValueError(f"Booking constraint failed: {err}") from err
    except sqlite3.Error as err:
        if conn:
            conn.rollback()
        raise RuntimeError(f"Database error while creating booking: {err}") from err
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            conn.close()


def get_all_bookings():
    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("""
        SELECT
            b.booking_id,
            b.passenger_name,
            r.destination,
            r.bus_name,
            b.ticket_qty,
            b.seat_numbers,
            b.total_price,
            b.status
        FROM bookings b
        JOIN routes r ON b.route_id = r.route_id
        ORDER BY b.booking_id DESC
        """)
        return cursor.fetchall()
    except sqlite3.Error as err:
        raise RuntimeError(f"Failed to fetch bookings: {err}") from err
    finally:
        if conn:
            conn.close()


def update_booking_passenger(booking_id, new_passenger_name):
    if not new_passenger_name or not new_passenger_name.strip():
        raise ValueError("Passenger name cannot be empty.")

    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE;")

        cursor.execute(
            "UPDATE bookings SET passenger_name = ? WHERE booking_id = ?",
            (new_passenger_name.strip(), booking_id),
        )
        if cursor.rowcount == 0:
            conn.rollback()
            return "NOT_FOUND"

        conn.commit()
        return "UPDATED"
    except sqlite3.Error as err:
        if conn:
            conn.rollback()
        raise RuntimeError(f"Failed to update booking {booking_id}: {err}") from err
    finally:
        if conn:
            conn.close()


def delete_booking(booking_id):
    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE;")

        cursor.execute(
            "SELECT route_id, ticket_qty, status FROM bookings WHERE booking_id = ?",
            (booking_id,),
        )
        row = cursor.fetchone()
        if not row:
            conn.rollback()
            return "NOT_FOUND"

        route_id, ticket_qty, status = row
        if status == "CONFIRMED":
            cursor.execute(
                """
                UPDATE routes
                SET available_seats = available_seats + ?
                WHERE route_id = ?
                """,
                (ticket_qty, route_id),
            )

        cursor.execute("DELETE FROM bookings WHERE booking_id = ?", (booking_id,))
        conn.commit()
        return "DELETED"
    except sqlite3.Error as err:
        if conn:
            conn.rollback()
        raise RuntimeError(f"Failed to delete booking {booking_id}: {err}") from err
    finally:
        if conn:
            conn.close()


def update_route(route_id, new_price, new_available_seats):
    if new_price < 0 or new_available_seats < 0:
        raise ValueError("Price and available seats cannot be negative.")

    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE;")

        cursor.execute(
            """
            UPDATE routes
            SET price = ?, available_seats = ?
            WHERE route_id = ?
            """,
            (new_price, new_available_seats, route_id),
        )
        if cursor.rowcount == 0:
            conn.rollback()
            return "NOT_FOUND"

        conn.commit()
        return "UPDATED"
    except sqlite3.Error as err:
        if conn:
            conn.rollback()
        raise RuntimeError(f"Failed to update route {route_id}: {err}") from err
    finally:
        if conn:
            conn.close()


def delete_route(route_id):
    conn = None
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("BEGIN IMMEDIATE;")

        cursor.execute("DELETE FROM routes WHERE route_id = ?", (route_id,))
        if cursor.rowcount == 0:
            conn.rollback()
            return "NOT_FOUND"

        conn.commit()
        return "DELETED"
    except sqlite3.IntegrityError as err:
        if conn:
            conn.rollback()
        raise ValueError("Cannot delete a route that has existing bookings.") from err
    except sqlite3.Error as err:
        if conn:
            conn.rollback()
        raise RuntimeError(f"Failed to delete route {route_id}: {err}") from err
    finally:
        if conn:
            conn.close()