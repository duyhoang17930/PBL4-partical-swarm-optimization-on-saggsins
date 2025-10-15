from flask import Flask, request, jsonify # type: ignore
from flask_socketio import SocketIO, emit # type: ignore
import json

from model_trainer import ModelTrainer
from sagsins import SAGSINsSim
from app_logic import RoutingLogic
import threading
import time

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")

lock = threading.Lock()

# Initialize with cached models
print("🔄 Loading simulation with pre-trained models...")
sim = SAGSINsSim()
logic = RoutingLogic(sim)

# Check if pre-trained models are available
trainer = ModelTrainer()
cache_info = trainer.get_cache_info()
if cache_info:
    print(f"✅ Loaded {len(cache_info)} pre-trained PSO models")
    for signature, info in cache_info.items():
        print(f"   - {signature}: trained at {info['trained_at']}")
else:
    print("⚠️  No pre-trained models found. Run 'python train_script.py' first for faster routing.")

# Client tracking
connected_clients = set()
streaming_active = False

# Tự động cập nhật trạng thái node theo thời gian thực
SIM_INTERVAL = 0.04  # 40ms
def sim_update_loop():
    global streaming_active
    while True:
        with lock:
            sim.step(SIM_INTERVAL * 1.5)
            
            # Gửi vị trí real-time đến các client đã kết nối
            if streaming_active and connected_clients:
                pts = sim.positions()
                nodes = []
                for idx, (x, y, z, color) in enumerate(pts):
                    nodes.append({
                        'idx': idx, 
                        'x': x, 
                        'y': y, 
                        'z': z, 
                        'color': color, 
                        'name': sim.nodes[idx].name
                    })
                
                # Phát broadcast đến tất cả client
                socketio.emit('position_update', {'nodes': nodes})
                
        time.sleep(SIM_INTERVAL)

threading.Thread(target=sim_update_loop, daemon=True).start()

# WebSocket events
@socketio.on('connect')
def handle_connect():
    global streaming_active
    connected_clients.add(request.sid)
    streaming_active = True
    print(f'Client {request.sid} connected. Total clients: {len(connected_clients)}')
    
    # Gửi trạng thái hiện tại ngay khi connect
    with lock:
        pts = sim.positions()
        nodes = []
        for idx, (x, y, z, color) in enumerate(pts):
            nodes.append({
                'idx': idx, 
                'x': x, 
                'y': y, 
                'z': z, 
                'color': color, 
                'name': sim.nodes[idx].name
            })
    emit('initial_state', {'nodes': nodes})

@socketio.on('disconnect')
def handle_disconnect():
    global streaming_active
    connected_clients.discard(request.sid)
    if not connected_clients:
        streaming_active = False
    print(f'Client {request.sid} disconnected. Total clients: {len(connected_clients)}')

@socketio.on('request_route')
def handle_route_request(data):
    start_idx = data.get('start_idx')
    end_idx = data.get('end_idx')
    
    print(f"[DEBUG] Received route request: start={start_idx}, end={end_idx}")
    
    with lock:
        try:
            # ... validation ...
            
            edges, adjustable_edges = logic.prepare_edges()
            print(f"[DEBUG] Found {len(edges)} edges, {len(adjustable_edges)} adjustable")
            
            best_weights = trainer.get_best_weights(start_idx, end_idx)
            print(f"[DEBUG] Best weights: {best_weights}")
            
            route = logic.route_with_policy(edges, best_weights, start_idx, end_idx)
            print(f"[DEBUG] Route computed: {route}")

            if not route or len(route) < 2:
                print("[DEBUG] No valid route found")
                emit('route_response', {'route': [], 'error': 'No path found'})
            else:
                delay, energy = logic.compute_metrics(route, edges)
                print(f"[DEBUG] Metrics - delay: {delay}, energy: {energy}")
                
                response_data = {
                    'route': route,
                    'delay': delay,
                    'energy': energy
                }
                print(f"[DEBUG] Sending response: {response_data}")
                emit('route_response', response_data)

        except Exception as e:
            print(f"[ERROR] Exception in route request: {e}")
            import traceback
            traceback.print_exc()
            emit('route_response', {'route': [], 'error': str(e)})

# HTTP endpoints (giữ lại để backward compatibility)
@app.route('/route', methods=['POST'])
def find_route():
    data = request.json
    start_idx = data.get('start_idx')
    end_idx = data.get('end_idx')
    with lock:
        try:
            if start_idx is None or end_idx is None:
                return jsonify({'error': 'Missing start_idx or end_idx'}), 400
            if start_idx >= len(sim.nodes) or end_idx >= len(sim.nodes):
                return jsonify({'error': 'Invalid node indices'}), 400

            edges, adjustable_edges = logic.prepare_edges()
            best_weights = trainer.get_best_weights(start_idx, end_idx)
            route = logic.route_with_policy(edges, best_weights, start_idx, end_idx)

            if not route or len(route) < 2:
                return jsonify({'route': [], 'error': 'No path found'})
            return jsonify({'route': route})
        except Exception as e:
            return jsonify({'route': [], 'error': str(e)}), 500
        
@app.route('/state', methods=['GET'])
def get_state():
    with lock:
        # Lấy vị trí hiện tại của các node
        pts = sim.positions()  # [(x, y, z, color), ...]
        nodes = []
        for idx, (x, y, z, color) in enumerate(pts):
            nodes.append({'idx': idx, 'x': x, 'y': y, 'z': z, 'color': color, 'name': sim.nodes[idx].name})
    return jsonify({'nodes': nodes})

@app.route('/model_info', methods=['GET'])
def get_model_info():
    """Get information about cached models"""
    cache_info = trainer.get_cache_info()
    return jsonify({
        'cached_models': len(cache_info),
        'models': cache_info
    })

@app.route('/retrain_models', methods=['POST'])
def retrain_models():
    """Retrain all models (admin endpoint)"""
    try:
        with lock:
            trainer.clear_cache()
            
        # Run training in background thread
        def train_async():
            with lock:
                trainer.train_all_layer_combinations(epochs=50, particles=20)
                
        threading.Thread(target=train_async, daemon=True).start()
        
        return jsonify({
            'success': True, 
            'message': 'Retraining started in background'
        })
    except Exception as e:
        return jsonify({
            'success': False, 
            'error': str(e)
        }), 500
    


if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)
