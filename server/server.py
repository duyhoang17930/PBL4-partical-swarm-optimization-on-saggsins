from flask import Flask, request, jsonify # type: ignore
from flask_socketio import SocketIO, emit # type: ignore
import json
import os
import uuid
import datetime

from train_model.model_trainer import ModelTrainer
from server.sagsins import SAGSINsSim # type: ignore
from core.app_logic import RoutingLogic
import threading
import time
from flask_cors import CORS  # type: ignore

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})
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
                        'name': sim.nodes[idx].name,
                        'layer': sim.nodes[idx].layer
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

def save_route_results(route, start_idx, end_idx, delay, energy, path=r"d:\Python\PBL4\data\route_results.json"):
    """Save route result to JSON file for VPython client to pick up."""
    try:
        data = {
            "route": route if route is not None else [],
            "start_idx": start_idx,
            "end_idx": end_idx,
            "delay": delay if delay is not None else 0.0,
            "energy": energy if energy is not None else 0.0,
            "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
            "request_id": int(time.time() * 1000)  # millisecond timestamp as id
        }
        # Ensure directory exists
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"[DEBUG] Saved route results to {path}")
    except Exception as e:
        print(f"[ERROR] Failed to save route results: {e}")

# WebSocket events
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

            delay, energy = None, None
            if route and len(route) >= 2:
                delay, energy = logic.compute_metrics(route, edges)
                response_data = {
                    'route': route,
                    'delay': delay,
                    'energy': energy
                }
                # Save to file for VPython client
                save_route_results(route, start_idx, end_idx, delay, energy)
                print(f"[DEBUG] Metrics - delay: {delay}, energy: {energy}")
                emit('route_response', response_data)
            else:
                print("[DEBUG] No valid route found")
                # Save empty result as well so client sees attempt
                save_route_results([], start_idx, end_idx, 0.0, 0.0)
                emit('route_response', {'route': [], 'error': 'No path found'})

        except Exception as e:
            print(f"[ERROR] Exception in route request: {e}")
            import traceback
            traceback.print_exc()
            # Save error case as empty route with error info recorded optionally in file (keep schema)
            save_route_results([], start_idx, end_idx, 0.0, 0.0)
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
                # Save attempt (empty) so client sees it
                save_route_results([], start_idx, end_idx, 0.0, 0.0)
                return jsonify({'route': [], 'error': 'No path found'})
            # compute metrics and save
            delay, energy = logic.compute_metrics(route, edges)
            save_route_results(route, start_idx, end_idx, delay, energy)
            return jsonify({'route': route, 'delay': delay, 'energy': energy})
        except Exception as e:
            # Save empty result on error
            try:
                save_route_results([], start_idx, end_idx, 0.0, 0.0)
            except Exception:
                pass
            return jsonify({'route': [], 'error': str(e)}), 500

@app.route('/route/save', methods=['POST'])
def route_save_and_write():
    """Compute route and save results to route_results.json for the VPython client."""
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
                save_route_results([], start_idx, end_idx, 0.0, 0.0)
                return jsonify({'success': False, 'route': [], 'error': 'No path found'})
            delay, energy = logic.compute_metrics(route, edges)
            save_route_results(route, start_idx, end_idx, delay, energy)
            return jsonify({'success': True, 'route': route, 'delay': delay, 'energy': energy})
        except Exception as e:
            try:
                save_route_results([], start_idx, end_idx, 0.0, 0.0)
            except Exception:
                pass
            return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/shutdown', methods=['POST'])
def shutdown():
    """Attempt to shut down the server (use with caution)."""
    def _do_shutdown():
        time.sleep(0.5)
        # Try Werkzeug shutdown
        func = request.environ.get('werkzeug.server.shutdown')
        if func:
            try:
                func()
                print("[INFO] Werkzeug server shutdown invoked.")
                return
            except Exception as e:
                print(f"[WARN] Werkzeug shutdown failed: {e}")
        # Fallback to hard exit
        print("[INFO] Exiting process.")
        os._exit(0)

    threading.Thread(target=_do_shutdown, daemon=True).start()
    return jsonify({'success': True, 'message': 'Server shutdown scheduled'}), 200
    


if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)
