from flask import Flask, request, jsonify # type: ignore
from flask_socketio import SocketIO, emit, join_room # type: ignore
import json
import os
import uuid
import datetime
from typing import Tuple

from train_model.model_trainer import ModelTrainer
from server.sagsins import SAGSINsSim # type: ignore
from core.app_logic import RoutingLogic
import threading
import time
from flask_cors import CORS  # type: ignore

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})
# Use threading mode to avoid unexpected async/gevent/eventlet mismatches with websocket-client
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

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
# map socket sid -> client_id (UUID from client)
client_id_map = {}
# reverse map client_id -> sid (optional, helpful)
client_sid_map = {}

def _new_client_id():
    return uuid.uuid4().hex

# Keep client mapping in-memory only (no disk IO)
CLIENT_MAP = {}

def _load_client_map():
    return CLIENT_MAP

def _save_client_map(m: dict):
    CLIENT_MAP.clear()
    CLIENT_MAP.update(m or {})

def _get_or_create_http_client_key(payload_client=None, header_client=None, remote_addr=None):
    """
    Priority: header_client -> payload_client -> persistent mapping by remote_addr (IP).
    Avoid using source port because HTTP clients often use ephemeral ports per request.
    Returns (client_key, created_new_flag)
    """
    # Prefer header first (clients can set X-Client-ID persistently), then payload
    if header_client:
        return str(header_client), False
    if payload_client:
        return str(payload_client), False
    # fallback to per-IP persistent mapping (stable across multiple requests)
    ra = str(remote_addr or "unknown")
    m = _load_client_map()
    existing = m.get(ra)
    if existing:
        return existing, False
    new = _new_client_id()
    m[ra] = new
    _save_client_map(m)
    return new, True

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
                        'layer': getattr(sim.nodes[idx], 'layer', None)
                    })
                
                # Phát broadcast đến tất cả client (thêm broadcast explicitly) cùng timestamp
                try:
                    socketio.emit('position_update', {'nodes': nodes, 'server_ts': datetime.datetime.now(datetime.timezone.utc).isoformat()}, broadcast=True)
                except Exception:
                    # fallback to non-broadcast emit if environment doesn't support broadcast flag
                    try:
                        socketio.emit('position_update', {'nodes': nodes, 'server_ts': datetime.datetime.now(datetime.timezone.utc).isoformat()})
                    except Exception:
                        pass
                
        time.sleep(SIM_INTERVAL)

threading.Thread(target=sim_update_loop, daemon=True).start()

# WebSocket events
@socketio.on('connect')
def handle_connect():
    global streaming_active
    connected_clients.add(request.sid)
    streaming_active = True
    print(f'Client {request.sid} connected. Total clients: {len(connected_clients)}')

    # If we don't have a mapping for this sid, assign a UUID and inform the client
    if request.sid not in client_id_map:
        cid = _new_client_id()
        client_id_map[request.sid] = cid
        client_sid_map[cid] = request.sid
        try:
            emit('client_id_assigned', {'client_id': cid})
            print(f"[DEBUG] Assigned client_id {cid} to sid {request.sid}")
        except Exception:
            pass

    # Ensure the socket is joined to its client_id "room" immediately so emits to room=client_id are delivered.
    try:
        assigned_room = client_id_map.get(request.sid)
        if assigned_room:
            try:
                join_room(assigned_room)
                # best-effort: update reverse mapping too in case of reconnect
                client_sid_map[assigned_room] = request.sid
                print(f"[DEBUG] Joined room {assigned_room} for sid {request.sid}")
            except Exception:
                pass
    except Exception:
        pass

     # Gửi trạng thái hiện tại ngay khi connect (include assigned_client_id for this sid)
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
                 'name': sim.nodes[idx].name,
                 'layer': getattr(sim.nodes[idx], 'layer', None)
             })
     # include assigned client id for this sid so client can verify/persist
    assigned = client_id_map.get(request.sid)
    emit('initial_state', {'nodes': nodes, 'server_ts': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'assigned_client_id': assigned})

# new: allow client to register its stable client_id (UUID)
@socketio.on('register_client')
def handle_register_client(data):
    cid = (data or {}).get('client_id')
    if not cid:
        return
    # join room and keep mapping in-memory
    try:
        join_room(cid)
    except Exception:
        pass
    client_id_map[request.sid] = str(cid)
    client_sid_map[str(cid)] = request.sid
    print(f"[DEBUG] Registered client_id {cid} for sid {request.sid}")
    try:
        emit('client_id_ack', {'client_id': cid})
    except Exception:
        pass

@socketio.on('disconnect')
def handle_disconnect():
    global streaming_active
    connected_clients.discard(request.sid)
    # remove mapping if present
    if request.sid in client_id_map:
        cid = client_id_map.pop(request.sid, None)
        if cid:
            client_sid_map.pop(cid, None)
            print(f"[DEBUG] Unregistering client_id {cid} for sid {request.sid}")
    if not connected_clients:
        streaming_active = False
    print(f'Client {request.sid} disconnected. Total clients: {len(connected_clients)}')

# Server should NOT persist route files. Build result dict and return client_id.
def _build_result(route, start_idx, end_idx, delay, energy, client_id):
    return {
        "client_id": client_id,
        "route": route or [],
        "start_idx": start_idx,
        "end_idx": end_idx,
        "delay": delay or 0.0,
        "energy": energy or 0.0,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat()
    }

# WebSocket events
@socketio.on('request_route')
def handle_route_request(data):
    start_idx = data.get('start_idx') if isinstance(data, dict) else None
    end_idx = data.get('end_idx') if isinstance(data, dict) else None

    # Ưu tiên lấy client_id từ data trước, sau đó đến mapping, rồi header
    client_supplied = data.get('client_id') if isinstance(data, dict) else None
    client_mapped = client_id_map.get(request.sid)
    header_client = request.headers.get('X-Client-ID')

    # Ưu tiên: payload → mapping → header
    client_key = client_supplied or client_mapped or header_client

    # Nếu vẫn chưa có client_key, tạo mới và gán vào mapping
    if not client_key:
        client_key = _new_client_id()
        client_id_map[request.sid] = client_key
        client_sid_map[client_key] = request.sid
        try:
            emit('client_id_assigned', {'client_id': client_key})
            print(f"[DEBUG] Assigned new client_id {client_key} for sid {request.sid} during request handling")
        except Exception:
            pass

    print(f"[DEBUG] Received route request from client_key={client_key} (sid={request.sid}, payload={client_supplied}, mapped={client_mapped}, header={header_client}): start={start_idx}, end={end_idx}")

    with lock:
        try:
            edges, adjustable_edges = logic.prepare_edges()
            best_weights = trainer.get_best_weights(start_idx, end_idx)
            route = logic.route_with_policy(edges, best_weights, start_idx, end_idx)

            # create stable request id for this computation
            request_id = uuid.uuid4().hex

            if route and len(route) >= 2:
                delay, energy = logic.compute_metrics(route, edges)
                result = _build_result(route, start_idx, end_idx, delay, energy, client_key)
                result['request_id'] = request_id
                # emit to room (client_id) and also to specific sid (best-effort)
                try:
                    socketio.emit('route_result', result, room=client_key)
                except Exception:
                    pass
                sid = client_sid_map.get(client_key)
                if sid:
                    try:
                        socketio.emit('route_result', result, room=sid)
                    except Exception:
                        pass
                emit('route_response', result)
                # Return result so client-side emit(...) callback receives ACK payload
                return result
            else:
                result = _build_result([], start_idx, end_idx, 0.0, 0.0, client_key)
                result['request_id'] = request_id
                try:
                    socketio.emit('route_result', result, room=client_key)
                except Exception:
                    pass
                sid = client_sid_map.get(client_key)
                if sid:
                    try:
                        socketio.emit('route_result', result, room=sid)
                    except Exception:
                        pass
                emit('route_response', result)
                return result
        except Exception as e:
            print(f"[ERROR] Exception in route request: {e}")
            import traceback
            traceback.print_exc()
            request_id = uuid.uuid4().hex
            result = _build_result([], start_idx, end_idx, 0.0, 0.0, client_key)
            result['request_id'] = request_id
            # also return error dict for ACK
            return {'error': str(e), **result}

# HTTP endpoints: ensure they generate & return client_key if not provided
@app.route('/route', methods=['POST'])
def find_route():
    data = request.json or {}
    start_idx = data.get('start_idx')
    end_idx = data.get('end_idx')

    client_port = request.environ.get('REMOTE_PORT')
    # Pick key (header has priority now)
    client_key, created = _get_or_create_http_client_key(data.get('client_id'), request.headers.get('X-Client-ID'), request.remote_addr)
    assigned_client_id = client_key if created else None
    if created:
        print(f"[DEBUG] Created persistent client_id {client_key} for remote_addr {request.remote_addr}")

    # Debug info about what the server sees from the client
    print(f"[DEBUG] Incoming /route: payload_client={data.get('client_id')}, header_client={request.headers.get('X-Client-ID')}, remote={request.remote_addr} -> using {client_key}")

    with lock:
        try:
            if start_idx is None or end_idx is None:
                resp = {'error': 'Missing start_idx or end_idx', 'used_client_key': client_key}
                if assigned_client_id:
                    resp['assigned_client_id'] = assigned_client_id
                return jsonify(resp), 400
            if start_idx >= len(sim.nodes) or end_idx >= len(sim.nodes):
                resp = {'error': 'Invalid node indices', 'used_client_key': client_key}
                if assigned_client_id:
                    resp['assigned_client_id'] = assigned_client_id
                return jsonify(resp), 400

            edges, adjustable_edges = logic.prepare_edges()
            best_weights = trainer.get_best_weights(start_idx, end_idx)
            route = logic.route_with_policy(edges, best_weights, start_idx, end_idx)

            # generate request id
            request_id = uuid.uuid4().hex

            if not route or len(route) < 2:
                result = _build_result([], start_idx, end_idx, 0.0, 0.0, client_key)
                result['request_id'] = request_id
                # try to notify via socket (if registered), and also to sid
                try:
                    socketio.emit('route_result', result, room=client_key)
                except Exception:
                    pass
                sid = client_sid_map.get(client_key)
                if sid:
                    try:
                        socketio.emit('route_result', result, room=sid)
                    except Exception:
                        pass
                resp = {**result, 'error': 'No path found', 'used_client_key': client_key}
                if assigned_client_id:
                    resp['assigned_client_id'] = assigned_client_id
                return jsonify(resp)
            delay, energy = logic.compute_metrics(route, edges)
            result = _build_result(route, start_idx, end_idx, delay, energy, client_key)
            result['request_id'] = request_id
            try:
                socketio.emit('route_result', result, room=client_key)
            except Exception:
                pass
            sid = client_sid_map.get(client_key)
            if sid:
                try:
                    socketio.emit('route_result', result, room=sid)
                except Exception:
                    pass
            resp = result.copy()
            resp['used_client_key'] = client_key
            if assigned_client_id:
                resp['assigned_client_id'] = assigned_client_id
            return jsonify(resp)
        except Exception as e:
            try:
                result = _build_result([], start_idx, end_idx, 0.0, 0.0, client_key)
                result['request_id'] = uuid.uuid4().hex
            except Exception:
                result = {'request_id': uuid.uuid4().hex}
            resp = {'success': False, 'error': str(e), **result, 'used_client_key': client_key}
            if assigned_client_id:
                resp['assigned_client_id'] = assigned_client_id
            return jsonify(resp), 500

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

# Add HTTP snapshot endpoint so HTTP-polling clients get the same data
@app.route('/state', methods=['GET'])
def get_state():
    try:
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
                    'name': sim.nodes[idx].name,
                    'layer': getattr(sim.nodes[idx], 'layer', None)
                })
            return jsonify({'nodes': nodes, 'server_ts': datetime.datetime.now(datetime.timezone.utc).isoformat()
})
    except Exception as e:
        return jsonify({'nodes': [], 'error': str(e)}), 500
    

@app.route('/emit_route', methods=['POST'])
def emit_route():
    """Receive a route result (from browser JS) and emit 'route_result' to the specified client room/sid."""
    data = request.json or {}
    # Accept either envelope { "result": {...}, "client_id": "..." } or a raw result object
    result = data.get('result') if isinstance(data.get('result'), dict) else data
    # Try multiple candidate fields for client key so UI and client can use different names
    client_key = (data.get('client_id') or data.get('client_key') or
                  result.get('client_id') or result.get('used_client_key') or result.get('assigned_client_id'))
    if not isinstance(result, dict):
        return jsonify({'error': 'invalid payload'}), 400
    if not client_key:
        # helpful debug: return list of keys present
        present = list(data.keys()) + (list(result.keys()) if isinstance(result, dict) else [])
        msg = f"missing client_key; present_fields={present}"
        print(f"[WARN] /emit_route: {msg}")
        return jsonify({'error': 'missing client_key', 'present_fields': present}), 400

    try:
        # Ensure timestamp present
        if 'timestamp' not in result:
            result['timestamp'] = datetime.datetime.now(datetime.timezone.utc).isoformat()

        # Ensure the emitted payload includes the intended client id so clients can filter
        result['client_id'] = client_key

        print(f"[DEBUG] /emit_route: emitting to client_key={client_key} request_id={result.get('request_id')}")

        emitted = False
        # 1) Try emit to room named by client_key
        try:
            socketio.emit('route_result', result, room=client_key)
            emitted = True
        except Exception:
            pass

        # 2) Try known mapping client_id -> sid
        sid = client_sid_map.get(client_key)
        if sid:
            try:
                socketio.emit('route_result', result, room=sid)
                emitted = True
                print(f"[DEBUG] /emit_route: emitted to mapped sid {sid}")
            except Exception:
                pass

        # 3) Try to find any sid whose client_id mapping equals client_key
        if not emitted:
            matched_sids = [s for s, cid in client_id_map.items() if cid == client_key]
            if matched_sids:
                for s in matched_sids:
                    try:
                        socketio.emit('route_result', result, room=s)
                        print(f"[DEBUG] /emit_route: emitted to matched sid {s}")
                        emitted = True
                    except Exception:
                        pass

        # 4) Fallback: emit broadcast but we log that it's a fallback (clients must filter by client_id)
        if not emitted:
            print(f"[WARN] /emit_route: no matching room/sid for client_key={client_key}, broadcasting as fallback")
            try:
                socketio.emit('route_result', result)
                emitted = True
            except Exception:
                pass

        return jsonify({'success': True, 'emitted': emitted}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/toggle_labels', methods=['POST'])
def toggle_labels():
    """Receive a label-toggle request from the browser and emit to the VPython client (room=client_id)."""
    data = request.json or {}
    client_key = data.get('client_id') or data.get('client_key') or request.headers.get('X-Client-ID')
    show = data.get('show')
    # normalize show to boolean
    if isinstance(show, str):
        show_l = show.lower()
        show_bool = show_l in ('1', 'true', 'yes', 'on')
    else:
        show_bool = bool(show)

    if not client_key:
        return jsonify({'error': 'missing client_id'}), 400
    try:
        payload = {'show': show_bool}
        try:
            socketio.emit('toggle_labels', payload, room=client_key)
        except Exception:
            # fallback broadcast if room emit fails; clients must filter by client_id
            socketio.emit('toggle_labels', payload)
        print(f"[DEBUG] /toggle_labels: emitted toggle_labels show={show_bool} to client_key={client_key}")
        return jsonify({'success': True, 'client_key': client_key, 'show': show_bool}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)