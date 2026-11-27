import sqlite3
from pathlib import Path
from flask import Flask, render_template, request, redirect, url_for, jsonify

app = Flask(__name__)

# Store the database beside this Python file.
DATABASE = Path(__file__).with_name("inventory.db")

# Database setup and access

def get_db_connection():
    """Open a connection to the SQLite database."""
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    """Create the database tables if they do not already exist."""
    with get_db_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_name TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                unit_price REAL NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER,
                item_name TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                total REAL NOT NULL,
                sale_date TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (item_id) REFERENCES inventory (id)
            )
        """)

# Initialize tables when the application starts.
initialize_database()

# Home page

@app.route('/')
def home():
    return render_template('index.html')

# Inventory page

@app.route('/inventory', methods=['GET', 'POST'])
def inventory():
    if request.method == 'POST':
        item_name = request.form.get('item_name', '').strip()
        quantity = request.form.get('quantity', type=int)
        unit_price = request.form.get('unit_price', type=float)

        if not item_name or quantity is None or unit_price is None:
            return "Please provide an item name, quantity, and unit price.", 400

        if quantity < 0 or unit_price < 0:
            return "Quantity and unit price cannot be negative.", 400

        with get_db_connection() as connection:
            connection.execute("""
                INSERT INTO inventory (item_name, quantity, unit_price)
                VALUES (?, ?, ?)
            """, (item_name, quantity, unit_price))

        return redirect(url_for('inventory'))

    # Retrieve all inventory items from the database.
    with get_db_connection() as connection:
        inventory_items = connection.execute("""
            SELECT * FROM inventory ORDER BY item_name
        """).fetchall()

    return render_template(
        'inventory.html',
        inventory_items=inventory_items
    )

# Sales page

@app.route('/sales', methods=['GET', 'POST'])
def sales():
    if request.method == 'POST':
        item_id = request.form.get('item_id', type=int)
        quantity_sold = request.form.get('quantity', type=int)

        if item_id is None or quantity_sold is None or quantity_sold <= 0:
            return "Please select an item and enter a valid quantity.", 400

        with get_db_connection() as connection:
            item = connection.execute("""
                SELECT * FROM inventory WHERE id = ?
            """, (item_id,)).fetchone()

            if item is None:
                return "The selected inventory item does not exist.", 404

            if item['quantity'] < quantity_sold:
                return "Not enough inventory available to complete this sale.", 400

            total = quantity_sold * item['unit_price']

            # Save the sale.
            connection.execute("""
                INSERT INTO sales (item_id, item_name, quantity, unit_price, total)
                VALUES (?, ?, ?, ?, ?)
            """, (
                item_id,
                item['item_name'],
                quantity_sold,
                item['unit_price'],
                total
            ))

            # Reduce the inventory quantity.
            connection.execute("""
                UPDATE inventory
                SET quantity = quantity - ?
                WHERE id = ?
            """, (quantity_sold, item_id))

        return redirect(url_for('sales'))

    # Retrieve sales records and available inventory items.
    with get_db_connection() as connection:
        sales_records = connection.execute("""
            SELECT * FROM sales ORDER BY sale_date DESC
        """).fetchall()

        inventory_items = connection.execute("""
            SELECT * FROM inventory WHERE quantity > 0 ORDER BY item_name
        """).fetchall()

    return render_template(
        'sales.html',
        sales_records=sales_records,
        inventory_items=inventory_items
    )

# Reports page

@app.route('/reports')
def reports():
    with get_db_connection() as connection:
        inventory_items = connection.execute("""
            SELECT * FROM inventory ORDER BY item_name
        """).fetchall()

        sales_records = connection.execute("""
            SELECT * FROM sales ORDER BY sale_date DESC
        """).fetchall()

        summary = connection.execute("""
            SELECT
                COUNT(*) AS total_sales,
                COALESCE(SUM(quantity), 0) AS units_sold,
                COALESCE(SUM(total), 0) AS total_revenue
            FROM sales
        """).fetchone()

    return render_template(
        'reports.html',
        inventory_items=inventory_items,
        sales_records=sales_records,
        summary=summary
    )

# JSON data intake/retrieval

# send and retrieve data without using an HTML form.

@app.route('/api/inventory', methods=['GET', 'POST'])
def inventory_api():
    if request.method == 'POST':
        data = request.get_json(silent=True) or {}

        item_name = str(data.get('item_name', '')).strip()
        quantity = data.get('quantity')
        unit_price = data.get('unit_price', 0)

        if not item_name:
            return jsonify({'error': 'item_name is required'}), 400

        try:
            quantity = int(quantity)
            unit_price = float(unit_price)
        except (TypeError, ValueError):
            return jsonify({'error': 'quantity must be an integer and unit_price must be a number'}), 400

        if quantity < 0 or unit_price < 0:
            return jsonify({'error': 'quantity and unit_price cannot be negative'}), 400

        with get_db_connection() as connection:
            cursor = connection.execute("""
                INSERT INTO inventory (item_name, quantity, unit_price)
                VALUES (?, ?, ?)
            """, (item_name, quantity, unit_price))
            item_id = cursor.lastrowid

        return jsonify({'message': 'Inventory item added', 'id': item_id}), 201

    with get_db_connection() as connection:
        items = connection.execute("""
            SELECT * FROM inventory ORDER BY item_name
        """).fetchall()

    return jsonify([dict(item) for item in items])


@app.route('/api/sales', methods=['GET'])
def sales_api():
    with get_db_connection() as connection:
        records = connection.execute("""
            SELECT * FROM sales ORDER BY sale_date DESC
        """).fetchall()

    return jsonify([dict(record) for record in records])


# Launch the Flask application.
if __name__ == '__main__':
    app.run(debug=True)

