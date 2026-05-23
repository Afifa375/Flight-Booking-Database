import pyodbc

def get_connection():
    conn = pyodbc.connect(
        "DRIVER={ODBC Driver 17 for SQL Server};"
        "SERVER=Ayesha1510\\SQLEXPRESS;"
        "DATABASE=FlightBookingDB;"
        "Trusted_Connection=yes;"
        "TrustServerCertificate=yes;"
    )
    return conn