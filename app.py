from flask import Flask, request, jsonify
from flask_cors import CORS
from supabase import create_client, Client
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
import json

app = Flask(__name__)
CORS(app)  # Allow your website to call this API

# Supabase Configuration
SUPABASE_URL = 'https://joacqpwfcgqksytwmjpp.supabase.co'
SUPABASE_KEY = 'sb_publishable_1yQyD_7IVY-dX1EotfM0vQ_1Ay3-IkT'
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# Email Configuration (using your email)
EMAIL_ADDRESS = "framormanganye@gmail.com"
EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD")  # You'll set this in Render

def send_order_confirmation(order):
    """Send email confirmation to customer"""
    try:
        msg = MIMEMultipart()
        msg['From'] = EMAIL_ADDRESS
        msg['To'] = order['customer_email']
        msg['Subject'] = f"✅ Order Confirmed - Errol Kotas #{order['order_number']}"
        
        # Build email body
        items_html = ""
        for item in order['items']:
            items_html += f"<li>{item['name']} x{item['quantity']} - R{item['price'] * item['quantity']:.2f}</li>"
        
        body = f"""
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; }}
                .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                .header {{ background: #E4002B; color: white; padding: 20px; text-align: center; }}
                .content {{ padding: 20px; }}
                .footer {{ background: #f5f5f5; padding: 10px; text-align: center; font-size: 12px; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>🍟 Errol Kotas</h1>
                    <p>Order Confirmation</p>
                </div>
                <div class="content">
                    <h2>Hello {order['customer_name']}!</h2>
                    <p>Thank you for your order! We're preparing it now.</p>
                    
                    <h3>Order #{order['order_number']}</h3>
                    <ul>
                        {items_html}
                    </ul>
                    
                    <p><strong>Total:</strong> R{order['total']:.2f}</p>
                    <p><strong>Delivery Address:</strong> {order['delivery_address']}</p>
                    <p><strong>Estimated Delivery:</strong> 25-35 minutes</p>
                    
                    <p>You can track your order status here:</p>
                    <a href="https://your-site.com/track?order={order['order_number']}">Track Order</a>
                </div>
                <div class="footer">
                    <p>Errol Kotas - Premium Kota Chips & Fast Food</p>
                    <p>Call us: 060 905 0450 | WhatsApp: Same number</p>
                </div>
            </div>
        </body>
        </html>
        """
        
        msg.attach(MIMEText(body, 'html'))
        
        # Send email (you'll need to enable "Less secure app access" or use App Password)
        # For Gmail, use App Password: https://myaccount.google.com/apppasswords
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
        server.send_message(msg)
        server.quit()
        
        return True
    except Exception as e:
        print(f"Email error: {e}")
        return False

@app.route('/api/orders', methods=['POST'])
def create_order():
    """Save order to Supabase and send email"""
    try:
        data = request.json
        
        # Generate order number
        order_number = f"EK{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        # Prepare order for database
        order_data = {
            'order_number': order_number,
            'customer_name': data['name'],
            'customer_phone': data['phone'],
            'customer_email': data['email'],
            'delivery_address': data['address'],
            'items': data['items'],
            'total': data['total'],
            'status': 'pending',
            'payment_method': data.get('paymentMethod', 'cash'),
            'delivery_time': data.get('deliveryTime', 'asap'),
            'created_at': datetime.now().isoformat()
        }
        
        # Save to Supabase
        result = supabase.table('orders').insert(order_data).execute()
        
        # Send email confirmation
        send_order_confirmation(order_data)
        
        # Update inventory (subtract stock)
        for item in data['items']:
            # Get current stock
            stock_result = supabase.table('inventory').select('stock_quantity').eq('product_name', item['name']).execute()
            if stock_result.data:
                current_stock = stock_result.data[0]['stock_quantity']
                new_stock = current_stock - item['quantity']
                supabase.table('inventory').update({'stock_quantity': new_stock}).eq('product_name', item['name']).execute()
        
        return jsonify({
            'success': True,
            'order_number': order_number,
            'message': 'Order placed successfully!'
        }), 201
        
    except Exception as e:
        print(f"Error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/orders', methods=['GET'])
def get_orders():
    """Get all orders (admin only - add auth later)"""
    try:
        result = supabase.table('orders').select('*').order('created_at', desc=True).execute()
        return jsonify(result.data), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<order_number>/status', methods=['PUT'])
def update_order_status(order_number):
    """Update order status (preparing → delivery → delivered)"""
    try:
        data = request.json
        new_status = data.get('status')
        
        # Get current order
        order_result = supabase.table('orders').select('*').eq('order_number', order_number).execute()
        if not order_result.data:
            return jsonify({'error': 'Order not found'}), 404
        
        old_status = order_result.data[0]['status']
        
        # Update status
        supabase.table('orders').update({'status': new_status}).eq('order_number', order_number).execute()
        
        # Log status change
        supabase.table('order_status_logs').insert({
            'order_id': order_result.data[0]['id'],
            'old_status': old_status,
            'new_status': new_status
        }).execute()
        
        return jsonify({'success': True, 'status': new_status}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory', methods=['GET'])
def get_inventory():
    """Get all inventory items"""
    try:
        result = supabase.table('inventory').select('*').execute()
        return jsonify(result.data), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/<product_name>', methods=['PUT'])
def update_inventory(product_name):
    """Update stock for a product"""
    try:
        data = request.json
        new_stock = data.get('stock_quantity')
        
        supabase.table('inventory').update({
            'stock_quantity': new_stock,
            'last_updated': datetime.now().isoformat()
        }).eq('product_name', product_name).execute()
        
        return jsonify({'success': True}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get dashboard statistics"""
    try:
        # Total orders today
        today = datetime.now().date().isoformat()
        today_orders = supabase.table('orders').select('*').gte('created_at', today).execute()
        
        # Total revenue
        all_orders = supabase.table('orders').select('total').execute()
        total_revenue = sum(order['total'] for order in all_orders.data)
        
        # Pending orders
        pending_orders = supabase.table('orders').select('*').eq('status', 'pending').execute()
        
        return jsonify({
            'total_orders': len(all_orders.data),
            'today_orders': len(today_orders.data),
            'total_revenue': total_revenue,
            'pending_orders': len(pending_orders.data)
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)