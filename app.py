from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
from db import get_connection
from datetime import date

app = Flask(__name__)
app.secret_key = 'flightbooking_secret_123'

@app.route('/')
def home():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT AirportCode, City FROM Airports ORDER BY City") 
    airports = cursor.fetchall()
    conn.close()
    return render_template('home.html', airports=airports, today=date.today().isoformat())

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        fullname = request.form['name']
        email    = request.form['email']
        password = generate_password_hash(request.form['password'])
        phone    = request.form.get('phone', '')
        try:
            conn = get_connection()
            conn.execute(
                "INSERT INTO Users (FullName, Email, Password, Phone, Role) VALUES (?,?,?,?,'user')",
                fullname, email, password, phone
            )
            conn.commit()
            conn.close()
            flash('Account created! Please login.', 'success')
            return redirect(url_for('login'))
        except:
            flash('Email already registered.', 'danger')
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email    = request.form['email']
        password = request.form['password']
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM Users WHERE Email = ?", email)
        user = cursor.fetchone()
        conn.close()
        if user and check_password_hash(user.Password, password):
            session['user_id']   = user.UserID
            session['user_name'] = user.FullName
            flash(f'Welcome, {user.FullName}!', 'success')
            return redirect(url_for('home'))
        else:
            flash('Invalid email or password.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out.', 'info')
    return redirect(url_for('home'))

@app.route('/search', methods=['POST'])
def search():
    origin      = request.form['origin']
    destination = request.form['destination']
    travel_date = request.form['date']
    seats       = int(request.form['seats'])
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT FlightID, FlightNumber, Origin, Destination,
               DepartureTime, ArrivalTime, PricePerSeat, AvailableSeats
        FROM Flights
        WHERE Origin = ?
          AND Destination = ?
          AND CAST(DepartureTime AS DATE) = ?
          AND AvailableSeats >= ?
        ORDER BY DepartureTime
    """, origin, destination, travel_date, seats)
    flights = cursor.fetchall()
    conn.close()
    return render_template('results.html',
                           flights=flights,
                           origin=origin,
                           destination=destination,
                           date=travel_date,
                           seats=seats)

@app.route('/book/<int:flight_id>', methods=['GET', 'POST'])
def book(flight_id):
    if 'user_id' not in session:
        flash('Please login to book a flight.', 'warning')
        return redirect(url_for('login'))
    seats  = int(request.args.get('seats', 1))
    conn   = get_connection()
    cursor = conn.cursor()
    if request.method == 'POST':
        seats = int(request.form['seats'])
        cursor.execute("SELECT PricePerSeat FROM Flights WHERE FlightID = ?", flight_id)
        price = cursor.fetchone().PricePerSeat
        total = price * seats
        cursor.execute("""
            INSERT INTO Bookings (UserID, FlightID, TotalPassengers, TotalAmount, Status)
            OUTPUT INSERTED.BookingID
            VALUES (?, ?, ?, ?, 'Confirmed')
        """, session['user_id'], flight_id, seats, total)
        booking_id = cursor.fetchone()[0]
        for i in range(seats):
            cursor.execute("""
                INSERT INTO Passengers (BookingID, FullName, CNIC, SeatNumber, Age)
                VALUES (?, ?, ?, ?, ?)
            """, booking_id,
                 request.form[f'name_{i}'],
                 request.form[f'cnic_{i}'],
                 request.form.get(f'seat_{i}', 'TBA'),
                 request.form.get(f'age_{i}', 0))
        cursor.execute("""
            INSERT INTO Payments (BookingID, Amount, Method, Status)
            VALUES (?, ?, ?, 'Paid')
        """, booking_id, total, request.form.get('payment_method', 'Card'))
        cursor.execute("""
            UPDATE Flights SET AvailableSeats = AvailableSeats - ?
            WHERE FlightID = ?
        """, seats, flight_id)
        conn.commit()
        conn.close()
        return redirect(url_for('confirm', booking_id=booking_id))
    cursor.execute("""
        SELECT FlightID, FlightNumber, Origin, Destination,
               DepartureTime, ArrivalTime, PricePerSeat
        FROM Flights WHERE FlightID = ?
    """, flight_id)
    flight = cursor.fetchone()
    conn.close()
    return render_template('book.html', flight=flight, seats=seats)

@app.route('/confirm/<int:booking_id>')
def confirm(booking_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT b.BookingID, b.TotalAmount, b.TotalPassengers, b.Status,
               f.FlightNumber, f.Origin, f.Destination,
               f.DepartureTime, f.ArrivalTime
        FROM Bookings b
        JOIN Flights f ON b.FlightID = f.FlightID
        WHERE b.BookingID = ? AND b.UserID = ?
    """, booking_id, session['user_id'])
    booking = cursor.fetchone()
    cursor.execute(
        "SELECT FullName, CNIC, SeatNumber FROM Passengers WHERE BookingID = ?",
        booking_id)
    passengers = cursor.fetchall()
    conn.close()
    return render_template('confirm.html', booking=booking, passengers=passengers)

@app.route('/my-bookings')
def my_bookings():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT b.BookingID, b.TotalAmount, b.TotalPassengers,
               b.Status, b.BookingDate,
               f.FlightNumber, f.Origin, f.Destination, f.DepartureTime
        FROM Bookings b
        JOIN Flights f ON b.FlightID = f.FlightID
        WHERE b.UserID = ?
        ORDER BY b.BookingDate DESC
    """, session['user_id'])
    bookings = cursor.fetchall()
    conn.close()
    return render_template('my_bookings.html', bookings=bookings)

@app.route('/cancel', methods=['POST'])
def cancel():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    booking_id = request.form['booking_id']
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT FlightID, TotalPassengers FROM Bookings
        WHERE BookingID = ? AND UserID = ?
    """, booking_id, session['user_id'])
    booking = cursor.fetchone()
    if booking:
        cursor.execute("""
            UPDATE Bookings SET Status = 'Cancelled'
            WHERE BookingID = ? AND UserID = ?
        """, booking_id, session['user_id'])
        cursor.execute("""
            UPDATE Flights SET AvailableSeats = AvailableSeats + ?
            WHERE FlightID = ?
        """, booking.TotalPassengers, booking.FlightID)
        conn.commit()
        flash('Booking cancelled.', 'info')
    conn.close()
    return redirect(url_for('my_bookings'))

if __name__ == '__main__':
    app.run(debug=True)