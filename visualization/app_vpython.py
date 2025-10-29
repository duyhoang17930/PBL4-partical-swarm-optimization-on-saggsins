from vpython import sphere, vector, color, curve, button, scene, label, menu, wtext, rate
import requests
import threading
import time
import numpy as np
from server.sagsins import EARTH_RADIUS_KM
from visualization.static import _setup_layout
import socketio
import os
import portalocker
import json
import uuid


class VPythonApp:
    def __init__(self):
        self.nodes = []
        self.node_labels = []
        self.route_curve = None
        self.running = True
        self.start_idx = None
        self.end_idx = None
        self.delay = None
        self.energy = None
        self.route_segments = []
        self.websocket_client = None
        self.use_websocket = True
        self.labels_visible = True
        self.routes_found_count = 0
        self._watch_target_request_id = None
        self._per_request_last_ts = {}

        # In-memory route history (most recent first). Each entry: dict(timestamp, path, hops, delay_ms, energy)
        self._route_history = []
        # Ensure initial empty history is pushed to UI
        try:
            self._update_html("route-history", self._format_route_history_html(), html=True)
        except Exception:
            pass
        
        # file-watch state for route_results.json
        # local results file per client (saved by client)
        self._results_path = None
        self._last_results_mtime = 0
        self._last_results_request_id = None

        # unique id for this VPython client instance (used to identify saved route entry)
        # persist VPython client id so repeated runs keep same id
        
        self.client_id = self._load_or_create_client_id()
        self._client_id_path = rf"d:\Python\PBL4\data\vpy_client_id_{self.client_id}.txt"
        # local results file path for this client
        self._local_results_path = rf"d:\Python\PBL4\data\route_results_{self.client_id}.json"
        print(f"[DEBUG] VPython client_id = {self.client_id}")
        self._watch_target_request_id = str(self.client_id)
        # pending routes keyed by request_id (or client_id) when nodes not ready yet
        self._pending_routes = {}

        # Tạo layout với 2 panels
        _setup_layout(self,scene,self.client_id)
        
        # Tạo cửa sổ VPython
        # Clear the built-in VPython title to avoid duplicate display (we render it in HTML header)
        # Keep an initial canvas size but actual canvas height/width is controlled via CSS below
        scene.width = 800
        scene.height = 500
        scene.background = color.black

        # Tạo các đối tượng cơ bản
        self._create_earth()
        self._create_controls()
        self._sync_state_thread()

        # Start dedicated watcher thread for route_results.json so VPython draws
        # immediately when the server writes a new route file.
        threading.Thread(target=self._watch_results_file, daemon=True).start()

    def _create_earth(self):
        # Tạo quả cầu Trái Đất
        sphere(pos=vector(0, 0, 0), radius=2, texture="assets/earth.png", opacity=0.8)

        # Vẽ các vòng tròn đại diện cho quỹ đạo
        for i, alt in enumerate([6400, 6300, 11000, 20000]):
            r = (EARTH_RADIUS_KM + alt) / EARTH_RADIUS_KM
            theta = np.linspace(0, 2 * np.pi, 100)
            x = r * np.cos(theta)
            y = r * np.sin(theta)
            z = np.zeros_like(theta)
            curve(pos=[vector(x[i], y[i], z[i]) for i in range(len(theta))], 
                  color=color.white, radius=0.01)

    def _create_controls(self):
        # Controls are now pure HTML in the right panel; keep a minimal hidden wrapper to avoid issues.
        scene.append_to_caption("\n<div id='controls-wrapper' style='display:none;'></div>")

    def _update_html(self, element_id, value, html=False):
        """Append a small DIV that the page-side runner will consume to update UI elements.
        If html=True the runner will set innerHTML (use with trusted content only).
        """
        safe_value = str(value).replace("'", "&#39;").replace("\n", " ")
        html_flag = '1' if html else '0'
        scene.append_to_caption(f"<div class='vpy-update' data-target='{element_id}' data-value='{safe_value}' data-html='{html_flag}' style='display:none;'></div>")

    def _sync_state_thread(self):
        threading.Thread(target=self._sync_state, daemon=True).start()

    def _load_or_create_client_id(self):
        try:
            # Try to read existing persisted client id
            if os.path.exists(self._client_id_path):
                with open(self._client_id_path, 'r', encoding='utf-8') as f:
                    cid = f.read().strip()
                    if cid:
                        return cid
            # Not found: create and persist a new one
            cid = uuid.uuid4().hex
            os.makedirs(os.path.dirname(self._client_id_path), exist_ok=True)
            with open(self._client_id_path, 'w', encoding='utf-8') as f:
                f.write(cid)
            print(f"[INFO] Created and persisted new client_id: {cid}")
            return cid
        except Exception as e:
            print(f"[WARN] Failed reading/writing client_id file: {e}")
            return uuid.uuid4().hex

    def _toggle_node_labels(self, show=True):
        # Bật/tắt hiển thị tên node
        if hasattr(self, "labels_visible"):
            self.labels_visible = show
        else:
            self.labels_visible = True 

        for label_obj in self.node_labels:
            label_obj.visible = self.labels_visible

    def _save_client_id_if_missing(self, cid):
        # only write server-assigned id if we don't already have one persisted
        try:
            # Persist only if file isn't present (don't overwrite user's existing id)
            if not os.path.exists(self._client_id_path):
                os.makedirs(os.path.dirname(self._client_id_path), exist_ok=True)
                with open(self._client_id_path, 'w', encoding='utf-8') as f:
                    f.write(str(cid))
                self.client_id = str(cid)
                print(f"[DEBUG] Persisted server-assigned client_id {cid}")
        except Exception:
            pass

    def _init_websocket(self):
        try:
            self.websocket_client = socketio.Client()

            @self.websocket_client.event
            def connect():
                print(" WebSocket: Kết nối thành công!")
                self._update_html("connection-type", "WebSocket ")
                # inform server of stable client_id (safe even if server already assigned)
                try:
                    self.websocket_client.emit('register_client', {'client_id': self.client_id})
                    print(f"[DEBUG] Sent register_client {self.client_id}")
                except Exception:
                    print("[WARN] Failed emitting register_client on connect")
                    pass

            # handle server assigning client id (only accept if we have none persisted)
            @self.websocket_client.on('client_id_assigned')
            def on_client_id_assigned(data):
                try:
                    cid = (data or {}).get('client_id')
                    if cid:
                        # Cập nhật self.client_id TRƯỚC KHI emit
                        self._save_client_id_if_missing(cid)
                        self.client_id = cid
                        # update hidden DOM so static JS will send the correct current client id
                        try:
                            self._update_html("vpy-client-id", str(self.client_id))
                        except Exception:
                            pass
                        print(f"[DEBUG] Received client_id_assigned: {cid}")

                        # Đợi socket ổn định rồi emit lại
                        import time
                        time.sleep(0.5)
                        self.websocket_client.emit('register_client', {'client_id': self.client_id})
                        print(f"[DEBUG] Re-registered client_id {self.client_id}")
                except Exception as e:
                    print(f"[WARN] Failed in client_id_assigned: {e}")

            @self.websocket_client.on('client_id_ack')
            def on_client_id_ack(data):
                cid = (data or {}).get('client_id')
                if cid:
                    # ack from server; ensure file exists
                    self._save_client_id_if_missing(cid)
                    try:
                        self._update_html("vpy-client-id", str(cid))
                    except Exception:
                        pass
                    print(f"[DEBUG] Received client_id_ack: {cid}")

            @self.websocket_client.event
            def disconnect():
                print(" WebSocket: Ngắt kết nối!")
                self._update_html("connection-type", "Disconnected ")
            
            @self.websocket_client.event
            def initial_state(data):
                nodes = data.get('nodes', [])
                # server_ts optional
                server_ts = data.get('server_ts')
                self._update_nodes(nodes)
                print(f"📡 WebSocket: Nhận {len(nodes)} nodes (ts={server_ts})")
            
            @self.websocket_client.event
            def position_update(data):
                nodes = data.get('nodes', [])
                server_ts = data.get('server_ts')
                self._update_nodes(nodes)
            
            @self.websocket_client.event
            def route_response(data):
                saved_key = data.get('saved_key')
                req_id = data.get('request_id')
                chosen_watch = saved_key or req_id or self.client_id
                if chosen_watch:
                    self._watch_target_request_id = str(chosen_watch)
                    print(f"[DEBUG] route_response:set watch target -> {self._watch_target_request_id}")
                print(f"[DEBUG] route_response payload: saved_key={saved_key} request_id={req_id} route={data.get('route')}")
                route = data.get('route', [])
                self.delay = data.get('delay', self.delay)
                self.energy = data.get('energy', self.energy)
                if route and len(route) >= 2:
                    valid_route = [idx for idx in route if 0 <= idx < len(self.nodes)]
                    if len(valid_route) >= 2:
                        self._draw_route(route)
                    else:
                        key = chosen_watch
                        self._pending_routes[key] = {'route': route, 'delay': self.delay, 'energy': self.energy}
                        print(f"[DEBUG] Stored pending route for key {key} (nodes not ready).")
                else:
                    print(" Không tìm thấy tuyến đường")
            
            @self.websocket_client.on('toggle_labels')
            def on_toggle_labels(data):
                try:
                    show = data.get('show') if isinstance(data, dict) else bool(data)
                    # normalize
                    if isinstance(show, str):
                        show = show.lower() in ('1', 'true', 'yes', 'on')
                    else:
                        show = bool(show)
                    print(f"[DEBUG] Received toggle_labels: show={show}")
                    self._toggle_node_labels(show)
                except Exception as e:
                    print(f"[WARN] Failed handling toggle_labels WS event: {e}")

            @self.websocket_client.on('route_result')
            def on_route_result(data):
                try:
                    # If the server included an intended client_id, ignore messages not for this client.
                    incoming_client = data.get('client_id')
                    if incoming_client is not None and str(incoming_client) != str(self.client_id):
                        print(f"[DEBUG] Ignoring route_result for other client_id={incoming_client}")
                        return
                    # normalize and persist locally
                    entry = {
                        "client_id": data.get('client_id') or self.client_id,
                        "route": data.get('route', []),
                        "start_idx": data.get('start_idx'),
                        "end_idx": data.get('end_idx'),
                        "delay": data.get('delay'),
                        "energy": data.get('energy'),
                        "timestamp": data.get('timestamp')
                    }
                    self._save_local_result(entry)
                    # draw if nodes ready
                    route = entry.get('route', [])
                    if route and len(route) >= 2:
                        valid_route = [idx for idx in route if 0 <= idx < len(self.nodes)]
                        if len(valid_route) >= 2:
                            self.delay = entry.get('delay', self.delay)
                            self.energy = entry.get('energy', self.energy)
                            self._draw_route(route)
                        else:
                            self._pending_routes[entry['request_id']] = {'route': route, 'delay': entry.get('delay'), 'energy': entry.get('energy')}
                except Exception as e:
                    print(f"[WARN] Failed handling route_result WS event: {e}")

            # Do not force 'websocket' transport — allow engineio to choose (fallback to polling if websocket unsupported).
            # Use wait=True so connect() blocks until handshake completes.
            self.websocket_client.connect('http://127.0.0.1:5000', wait=True)
            return True
            
        except Exception as e:
            print(f" WebSocket error: {e}")
            return False

    def _sync_state(self):
        if self.use_websocket and not self.websocket_client:
            websocket_success = self._init_websocket()
            if not websocket_success:
                print("🔄 Fallback to HTTP polling")
                self.use_websocket = False
                self._update_html("connection-type", "HTTP")
        
        if self.use_websocket and self.websocket_client and self.websocket_client.connected:
            print(" Sử dụng WebSocket real-time")
            while self.running:
                # keep WebSocket alive; node position updates arrive via websocket events
                time.sleep(5.0)
            return
        
        while self.running:
            # 1) HTTP state poll (existing)
            try:
                resp = requests.get('http://127.0.0.1:5000/state', timeout=2)
                if resp.status_code == 200:
                    data = resp.json()
                    nodes = data.get('nodes', [])
                    self._update_nodes(nodes)
            except:
                pass
                        
            time.sleep(2.0)

    def _watch_results_file(self):
        """Continuously watch the local results file for this client and draw new routes."""
        while self.running:
            try:
                if self._local_results_path and os.path.exists(self._local_results_path):
                    try:
                        mtime = os.path.getmtime(self._local_results_path)
                        # quick exit if file unchanged
                        if mtime == self._last_results_mtime:
                            time.sleep(0.8)
                            continue
                        self._last_results_mtime = mtime

                        with open(self._local_results_path, 'r', encoding='utf-8') as f:
                            all_entries = json.load(f) or {}
                    except Exception as e:
                        print(f" Warning: failed to read results file: {e}")
                        time.sleep(0.5)
                        continue

                    if not isinstance(all_entries, dict):
                        time.sleep(0.8)
                        continue

                    # debug: print available keys to help tracing
                    try:
                        print(f"[DEBUG] route_results.json keys: {list(all_entries.keys())[:10]}")
                    except Exception:
                        pass

                    target = self._watch_target_request_id
                    entry = None
                    entry_key = None

                    # primary: direct key lookup
                    if target and target in all_entries:
                        entry_key = target
                        entry = all_entries[target]
                    else:
                        # fallback: scan by client_key field
                        for k, v in all_entries.items():
                            try:
                                if not isinstance(v, dict):
                                    continue
                                if str(v.get('client_key')) == str(self.client_id) or str(v.get('request_id')) == str(target) or str(v.get('request_id')) == str(self.client_id):
                                    entry_key = k
                                    entry = v
                                    break
                            except Exception:
                                continue

                    if entry:
                        ts = entry.get('timestamp')
                        last_ts = self._per_request_last_ts.get(entry_key)
                        if ts != last_ts:
                            self._per_request_last_ts[entry_key] = ts
                            try:
                                self.delay = entry.get('delay', self.delay)
                                self.energy = entry.get('energy', self.energy)
                            except:
                                pass
                            route = entry.get('route', [])
                            if route and isinstance(route, (list, tuple)) and len(route) >= 2:
                                try:
                                    print(f"📁 Found route entry under key '{entry_key}' (request_id={entry.get('request_id')}, client_key={entry.get('client_key')}) - drawing/pending")
                                    valid_route = [idx for idx in route if 0 <= idx < len(self.nodes)]
                                    if len(valid_route) >= 2:
                                        self._draw_route(route)
                                    else:
                                        self._pending_routes[entry_key] = {'route': route, 'delay': self.delay, 'energy': self.energy}
                                        print(f"[DEBUG] Stored pending file-route for key {entry_key} (nodes not ready).")
                                except Exception as e:
                                    print(f" Error drawing route from file entry {entry_key}: {e}")
            except portalocker.exceptions.LockException:
                # File đang bị ghi -> chờ lần sau đọc
                time.sleep(0.5)
                continue
            except Exception:
                pass
            time.sleep(0.8)

    def _update_nodes(self, nodes):
        if len(self.nodes) != len(nodes):
            for obj in self.nodes + self.node_labels:
                obj.visible = False
            self.nodes = []
            self.node_labels = []
            # ...existing code...
            for n in nodes:
                r, g, b = map(float, n['color'].split(','))
                color = vector(r, g, b)
                node = sphere(pos=vector(n['x'], n['y'], n['z']), radius=0.03, color=color)
                label_obj = label(pos=node.pos, text=n['name'], xoffset=10, yoffset=10, height=10, box=False, visible=self.labels_visible)
                self.nodes.append(node)
                self.node_labels.append(label_obj)
                # ...existing code...

        else:
            for i, n in enumerate(nodes):
                self.nodes[i].pos = vector(n['x'], n['y'], n['z'])
                self.node_labels[i].pos = self.nodes[i].pos

        # Cập nhật UI: node count, last update, and populate select options + left node list
        self._update_html("node-count", str(len(nodes)))
        self._update_html("last-update", time.strftime('%H:%M:%S'))

        # Build options HTML for selects and node list HTML (include positions)
        try :
            options = ["<option value=''>Chọn...</option>"]
            list_items = []
            for n in nodes :
                options.append(f"<option value='{n['idx']}'>{n['idx']}: {n['name']}</option>")
                # include coordinates with limited precision
                x = f"{n['x']:.3f}" if isinstance(n.get('x'), (float,int)) else n.get('x')
                y = f"{n['y']:.3f}" if isinstance(n.get('y'), (float,int)) else n.get('y')
                z = f"{n['z']:.3f}" if isinstance(n.get('z'), (float,int)) else n.get('z')
                list_items.append(f"<div class='node-item'>{n['idx']}-{n['layer']}: {n['name']}<span style='float:right; opacity:.85; font-size:12px;'>({x}, {y}, {z})</span></div>")
            options_html = "".join(options)
            list_html = "".join(list_items) if list_items else "--"
            # push options into start-select and end-select (innerHTML)
            self._update_html("start-select", options_html, html=True)
            self._update_html("end-select", options_html, html=True)
            # update left panel node list (with positions)
            self._update_html("node-list", list_html, html=True)
        except Exception:
            pass

        # Ensure any existing route segments follow updated node positions
        try:
            self._refresh_route_positions()
        except Exception:
            pass

        # Try to draw any pending routes now that nodes have been updated
        try:
            self._attempt_draw_pending_routes()
        except Exception:
            pass

    def _attempt_draw_pending_routes(self):
        # Try all pending routes; remove those successfully drawn
        to_delete = []
        for key, info in list(self._pending_routes.items()):
            route = info.get('route', [])
            if not route:
                to_delete.append(key)
                continue
            valid_route = [idx for idx in route if 0 <= idx < len(self.nodes)]
            if len(valid_route) >= 2:
                try:
                    print(f"[DEBUG] Drawing pending route for key {key}")
                    self.delay = info.get('delay', self.delay)
                    self.energy = info.get('energy', self.energy)
                    self._draw_route(route)
                    to_delete.append(key)
                except Exception as e:
                    print(f"[DEBUG] Failed to draw pending route {key}: {e}")
        for k in to_delete:
            self._pending_routes.pop(k, None)

    # New helper to update route segment endpoints to current node positions
    def _refresh_route_positions(self):
        if not hasattr(self, 'route_indices') or not getattr(self, 'route_indices', None):
            return
        if not self.route_segments or not self.route_indices:
            return
        try:
            # route_indices is a list of node indices [n0, n1, n2, ...]; segments correspond to pairs
            for i in range(len(self.route_segments)):
                if i+1 >= len(self.route_indices):
                    continue
                idx_a = self.route_indices[i]
                idx_b = self.route_indices[i+1]
                # ensure indices valid
                if 0 <= idx_a < len(self.nodes) and 0 <= idx_b < len(self.nodes):
                    p1 = self.nodes[idx_a].pos
                    p2 = self.nodes[idx_b].pos
                    seg = self.route_segments[i]
                    # update positions so curve follows moving nodes
                    try:
                        seg.pos = [p1, p2]
                    except Exception:
                        # older VPython versions may require setting .clear() and .append; try fallback
                        try:
                            seg.visible = False
                            new_seg = curve(pos=[p1, p2], color=seg.color, radius=seg.radius)
                            self.route_segments[i] = new_seg
                        except Exception:
                            pass
        except Exception:
            # swallow errors; this is a best-effort update to follow node movement
            pass

    def _draw_route(self, route):
        # --- Kiểm tra route hợp lệ ---
        if not route or len(route) < 2:
            return

        valid_route = [idx for idx in route if 0 <= idx < len(self.nodes)]
        if len(valid_route) < 2:
            return

        self.route_indices = valid_route

        # --- Dọn sạch route cũ ---
        try:
            # Nếu có route_segments thì ẩn và xoá hết
            if getattr(self, 'route_segments', None):
                for seg in list(self.route_segments):
                    try:
                        seg.visible = False
                        if seg in scene.objects:
                            scene.objects.remove(seg)
                        if hasattr(seg, 'clear'):
                            seg.clear()
                        if hasattr(seg, 'delete'):
                            seg.delete()
                    except Exception:
                        pass
                self.route_segments.clear()

            # Quét toàn scene và xoá cứng mọi curve màu đỏ (tránh sót)
            for obj in list(scene.objects):
                try:
                    if isinstance(obj, curve) and getattr(obj, 'color', None) == color.red:
                        obj.visible = False
                        scene.objects.remove(obj)
                except Exception:
                    pass

            # Force VPython render refresh
            rate(5)

        except Exception as e:
            print(f"⚠️ Lỗi khi xoá route cũ: {e}")

        # --- Vẽ route mới ---
        self.route_segments = []
        try:
            for i in range(len(valid_route) - 1):
                p1 = self.nodes[valid_route[i]].pos
                p2 = self.nodes[valid_route[i + 1]].pos
                seg = curve(pos=[p1, p2], color=color.red, radius=0.02)
                self.route_segments.append(seg)

            # Cho VPython render lại
            rate(1)
        except Exception as e:
            print(f"❌ Lỗi vẽ tuyến: {e}")
            return

        # --- Cập nhật thông tin UI ---
        try:
            route_names = [self.node_labels[idx].text for idx in valid_route]
            route_path = " → ".join(route_names)
            delay_ms = (self.delay * 1000) if self.delay is not None else 0
            energy = self.energy if self.energy is not None else 0
            # Append to in-memory history (most recent first)
            try:
                hist_entry = {
                    "timestamp": time.strftime('%Y-%m-%d %H:%M:%S'),
                    "path": route_path,
                    "hops": len(valid_route),
                    "delay_ms": f"{delay_ms:.2f} ms",
                    "energy": f"{energy:.2f}"
                }
                # insert at front and cap to 10
                self._route_history.insert(0, hist_entry)
                if len(self._route_history) > 10:
                    self._route_history = self._route_history[:10]
                # push HTML update to right-panel history (use html=True)
                try:
                    self._update_html("route-history", self._format_route_history_html(), html=True)
                except Exception:
                    pass
            except Exception:
                pass
            self.routes_found_count = getattr(self, 'routes_found_count', 0) + 1

            self._update_html("show-route-details", "1")
            self._update_html("route-delay", f"{delay_ms:.2f} ms")
            self._update_html("route-energy", f"{energy:.2f}")
            self._update_html("route-hops", str(len(valid_route)))
            self._update_html("route-path", route_path)
            self._update_html("routes-found", str(self.routes_found_count))
            self._update_html("avg-delay", f"{delay_ms:.1f}")

            print(f"✅ Tuyến mới: {len(valid_route)} hops, {delay_ms:.2f}ms")

        except Exception as e:
            print(f"⚠️ Lỗi cập nhật UI: {e}")

    def _format_route_history_html(self):
        """Return an HTML table (string) representing up to last 10 history entries."""
        try:
            rows = []
            rows.append("<table id='route-history-table' style='width:100%; border-collapse:collapse;'>")
            rows.append("<thead><tr style='text-align:left; border-bottom:1px solid rgba(255,255,255,0.06);'><th style='padding:6px;'>Time</th><th style='padding:6px;'>Path</th><th style='padding:6px;'>Hops</th><th style='padding:6px;'>Delay</th><th style='padding:6px;'>Energy</th></tr></thead>")
            rows.append("<tbody>")
            for e in self._route_history:
                ts = e.get('timestamp','--')
                path = e.get('path','--')
                hops = e.get('hops','--')
                delay = e.get('delay_ms','--')
                energy = e.get('energy','--')
                rows.append(f"<tr style='border-bottom:1px solid rgba(255,255,255,0.02);'><td style='padding:6px; font-size:12px;'>{ts}</td><td style='padding:6px; font-size:12px; color:#3b8dff;'>{path}</td><td style='padding:6px; font-size:12px;'>{hops}</td><td style='padding:6px; font-size:12px;'>{delay}</td><td style='padding:6px; font-size:12px;'>{energy}</td></tr>")
            rows.append("</tbody></table>")
            if not self._route_history:
                rows.append("<div style='margin-top:6px; font-size:12px; color:#ddd;'>Không có lịch sử</div>")
            return "".join(rows)
        except Exception:
            return "<div style='font-size:12px;color:#ddd;'>Không thể hiển thị lịch sử</div>"

    def _auto_find_and_draw_route(self):
        if not self.running:
            return
        if self.start_idx is not None and self.end_idx is not None:
            self.find_route(self.start_idx, self.end_idx)
        threading.Timer(3.0, self._auto_find_and_draw_route).start()

    def find_route(self, start_idx, end_idx):
        try:
            if (self.use_websocket and self.websocket_client and 
                self.websocket_client.connected):
                print(f"[DEBUG] WS emit request_route start={start_idx} end={end_idx} client_id={self.client_id}")
                result_container = {}
                ev = threading.Event()
                def _cb(data):
                    try:
                        result_container['data'] = data or {}
                    finally:
                        ev.set()
                try:
                    # emit with callback acknowledgement; server returns result from handler
                    self.websocket_client.emit('request_route', {
                        'start_idx': start_idx,
                        'end_idx': end_idx,
                        'client_id': self.client_id
                    }, callback=_cb)
                    # wait briefly for ACK (adjust timeout as needed)
                    if ev.wait(3.0):
                        data = result_container.get('data', {}) or {}
                        # process ACK payload same as HTTP response handling
                        route = data.get('route', [])
                        self.delay = data.get('delay', self.delay)
                        self.energy = data.get('energy', self.energy)
                        # persist server-assigned id if provided
                        assigned = data.get('assigned_client_id')
                        if assigned:
                            try:
                                os.makedirs(os.path.dirname(self._client_id_path), exist_ok=True)
                                with open(self._client_id_path, 'w', encoding='utf-8') as f:
                                    f.write(str(assigned))
                                self.client_id = str(assigned)
                                print(f"[DEBUG] Persisted assigned_client_id from server (ACK): {assigned}")
                            except Exception as e:
                                print(f"[WARN] Failed to persist assigned_client_id from ACK: {e}")
                        if route and len(route) >= 2:
                            valid_route = [idx for idx in route if 0 <= idx < len(self.nodes)]
                            if len(valid_route) >= 2:
                                self._draw_route(route)
                            else:
                                rid = data.get('request_id') or self.client_id
                                self._pending_routes[rid] = {'route': route, 'delay': self.delay, 'energy': self.energy}
                                print(f"[DEBUG] Stored pending WS route for key {rid} (nodes not ready).")
                        return
                    else:
                        print("[WARN] No WS ACK for request_route, falling back to HTTP")
                except Exception as e:
                    print(f"[WARN] WebSocket emit failed, falling back to HTTP: {e}")

            # fallback HTTP path
            url = 'http://127.0.0.1:5000/route'
            payload = {'start_idx': start_idx, 'end_idx': end_idx, 'client_id': self.client_id}
            headers = {'X-Client-ID': self.client_id}
            print(f"[DEBUG] HTTP POST {url} payload client_id={self.client_id}")
            resp = requests.post(url, json=payload, headers=headers, timeout=10)
            try:
                data = resp.json()
            except Exception:
                data = {}

            # If server created/returned an assigned_client_id, persist it immediately
            assigned = data.get('assigned_client_id')
            if assigned:
                try:
                    os.makedirs(os.path.dirname(self._client_id_path), exist_ok=True)
                    with open(self._client_id_path, 'w', encoding='utf-8') as f:
                        f.write(str(assigned))
                    self.client_id = str(assigned)
                    try:
                        self._update_html("vpy-client-id", str(self.client_id))
                    except Exception:
                        pass
                    print(f"[DEBUG] Persisted assigned_client_id from server: {assigned}")
                except Exception as e:
                    print(f"[WARN] Failed to persist assigned_client_id: {e}")

            if resp.status_code == 200:
                 saved_client = data.get('saved_client')
                 saved_ts = data.get('saved_ts')
                 rid = saved_client or saved_ts or data.get('request_id') or self.client_id
                 self._watch_target_request_id = rid
                 route = data.get('route', [])
                 self.delay = data.get('delay', 0)
                 self.energy = data.get('energy', 0)
                 if route and len(route) >= 2:
                     valid_route = [idx for idx in route if 0 <= idx < len(self.nodes)]
                     if len(valid_route) >= 2:
                         self._draw_route(route)
                     else:
                         self._pending_routes[rid] = {'route': route, 'delay': self.delay, 'energy': self.energy}
                         print(f"[DEBUG] Stored pending HTTP route for key {rid} (nodes not ready).")
            else:
                 print(f" Server error: {resp.status_code}")
                 
        except Exception as e:
             print(f" Lỗi kết nối: {e}")

    def run(self):
        self._auto_find_and_draw_route()
        while self.running:
            pass
        print(" Ứng dụng đã dừng.")

    def stop(self):
        self.running = False
        if self.websocket_client and self.websocket_client.connected:
            self.websocket_client.disconnect()
        print(" Ứng dụng đã dừng.")

    def _save_local_result(self, entry):
        """Atomically save a route result to a per-client local JSON file (Windows-safe, thread-safe)."""
        try:
            local_path = getattr(self, '_local_results_path', None)
            if not local_path:
                local_path = rf"d:\Python\PBL4\data\route_results_{self.client_id}.json"
                self._local_results_path = local_path
            os.makedirs(os.path.dirname(local_path), exist_ok=True)

            temp_path = f"{local_path}.tmp"

            # --- Ghi file mới ---
            for attempt in range(3):
                try:
                    with portalocker.Lock(local_path, 'a+', timeout=2):
                        existing_data = {}
                        if os.path.exists(local_path):
                            try:
                                with open(local_path, 'r', encoding='utf-8') as f:
                                    data = json.load(f)
                                    if isinstance(data, dict):
                                        existing_data = data
                            except Exception:
                                print(f"[WARN] JSON read error, resetting {local_path}")

                        req_id = entry.get('request_id') or entry.get('client_id') or uuid.uuid4().hex
                        existing_data[req_id] = entry

                        with open(temp_path, 'w', encoding='utf-8') as f:
                            json.dump(existing_data, f, ensure_ascii=False, indent=2)

                        # --- Thay thế an toàn ---
                        for i in range(10):
                            try:
                                if os.path.exists(local_path):
                                    try:
                                        os.remove(local_path)
                                    except PermissionError:
                                        print(f"[WARN] File still locked, waiting... ({i+1}/5)")
                                        time.sleep(0.2)
                                        continue
                                os.rename(temp_path, local_path)
                                break
                            except PermissionError:
                                time.sleep(0.2)
                        else:
                            print(f"[ERROR] Could not replace {local_path} after multiple retries.")
                            return

                        self._last_results_mtime = os.path.getmtime(local_path)
                        print(f"[DEBUG] ✅ Saved route result: {req_id} -> {local_path}")
                        return

                except portalocker.exceptions.LockException:
                    print(f"[WARN] File locked for write (attempt {attempt+1}/3), retrying...")
                    time.sleep(0.4)
            else:
                print(f"[ERROR] ❌ Could not acquire write lock for {local_path}")

        except Exception as e:
            print(f"[ERROR] ❌ Failed to save local route result: {e}")

