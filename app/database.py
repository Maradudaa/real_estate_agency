
import psycopg


def connect_db(username, password):
    connection = psycopg.connect(
        host="localhost",
        port=5432,
        dbname="real_estate_agency",
        user=username,
        password=password,
        connect_timeout=5
    )

    return connection
