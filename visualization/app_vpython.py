from vpython import sphere, vector, color, curve, button, scene, label, menu, wtext, rate
import requests
import threading
import time
import numpy as np
from server.sagsins import EARTH_RADIUS_KM
from visualization.static import _setup_layout
import socketio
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

        # Fixed server URL/port
        self.server_url = 'http://127.0.0.1:5000'

        # In-memory route history (most recent first). Each entry: dict(timestamp, path, hops, delay_ms, energy)
        self._route_history = []
        # Ensure initial empty history is pushed to UI
        try:
            self._update_html("route-history", self._format_route_history_html(), html=True)
        except Exception:
            pass
        
        # Remove file-based persistence; use a transient client id per run
        self.client_id = uuid.uuid4().hex
        print(f"[DEBUG] VPython client_id = {self.client_id}")
        self._watch_target_request_id = str(self.client_id)
        self._pending_routes = {}

        # Tạo layout với 2 panels (pass server_url so browser JS uses the same fixed URL)
        _setup_layout(self, scene, self.client_id, self.server_url)
        
        # Tạo cửa sổ VPython
        scene.width = 800
        scene.height = 500
        scene.background = color.black

        # Tạo các đối tượng cơ bản
        self._create_earth()
        self._create_controls()
        self._sync_state_thread()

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

            # handle server assigning client id (accept and update DOM; do not attempt file IO)
            @self.websocket_client.on('client_id_assigned')
            def on_client_id_assigned(data):
                try:
                    cid = (data or {}).get('client_id')
                    if cid:
                        # update transient client id and update hidden DOM so static JS reads the correct value
                        self.client_id = str(cid)
                        try:
                            self._update_html("vpy-client-id", str(self.client_id))
                        except Exception:
                            pass
                        print(f"[DEBUG] Received client_id_assigned: {cid}")

                        # Re-register to ensure socket room membership
                        import time
                        time.sleep(0.5)
                        try:
                            self.websocket_client.emit('register_client', {'client_id': self.client_id})
                            print(f"[DEBUG] Re-registered client_id {self.client_id}")
                        except Exception:
                            pass
                except Exception as e:
                    print(f"[WARN] Failed in client_id_assigned: {e}")

            @self.websocket_client.on('client_id_ack')
            def on_client_id_ack(data):
                cid = (data or {}).get('client_id')
                if cid:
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
                self._update_nodes(nodes)
            
            @self.websocket_client.event
            def route_response(data):
                # Server emits 'route_response' for both HTTP-triggered and WS-triggered route computations.
                # data should be a dict containing route, delay, energy, request_id, client_id or similar.
                saved_key = data.get('saved_key')
                req_id = data.get('request_id')
                chosen_watch = saved_key or req_id or data.get('client_id') or self.client_id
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
                        print(f"[DEBUG] Stored pending route for key {key} (nodes not ready yet).")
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

            # connect
            self.websocket_client.connect(self.server_url, wait=True)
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
                resp = requests.get(f'{self.server_url}/state', timeout=5.0)
                if resp.status_code == 200:
                    data = resp.json()
                    nodes = data.get('nodes', [])
                    self._update_nodes(nodes)
            except:
                pass
                        
            time.sleep(5.0)

    def _update_nodes(self, nodes):
        if len(self.nodes) != len(nodes):
            for obj in self.nodes + self.node_labels:
                obj.visible = False
            self.nodes = []
            self.node_labels = []

            for n in nodes:
                r, g, b = map(float, n['color'].split(','))
                color = vector(r, g, b)
                node = sphere(pos=vector(n['x'], n['y'], n['z']), radius=0.03, color=color)
                label_obj = label(pos=node.pos, text=n['name'], xoffset=10, yoffset=10, height=10, box=False, visible=self.labels_visible)
                self.nodes.append(node)
                self.node_labels.append(label_obj)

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
        # Nếu không có route_indices hoặc route_segments thì bỏ
        if not getattr(self, 'route_indices', None) or not getattr(self, 'route_segments', None):
            return
        try:
            # route_indices: [n0, n1, n2,...], route_segments length = len(route_indices)-1
            for i, seg in enumerate(self.route_segments):
                if i+1 >= len(self.route_indices):
                    continue
                idx_a = self.route_indices[i]
                idx_b = self.route_indices[i+1]
                if not (0 <= idx_a < len(self.nodes) and 0 <= idx_b < len(self.nodes)):
                    continue
                p1 = self.nodes[idx_a].pos
                p2 = self.nodes[idx_b].pos

                # Tái tạo arc mới theo vị trí hiện tại của 2 node
                try:
                    arc = self._arc_points(p1, p2, num_points=30)
                    # Gán lại toàn bộ pos (an toàn)
                    try:
                        seg.visible = False
                        if hasattr(seg, 'clear'):
                            seg.clear()
                        # assign new arc
                        seg.append(pos=arc)
                        seg.visible = True
                    except Exception:
                        # fallback: replace curve object entirely
                        new_seg = curve(color=seg.color, radius=getattr(seg, 'radius', 0.01), visible=False)
                        try:
                            new_seg.append(pos=arc)
                            new_seg.visible = True
                            # replace in list and hide old
                            try:
                                seg.visible = False
                            except Exception:
                                pass
                            self.route_segments[i] = new_seg
                        except Exception:
                            pass
                except Exception:
                    # ignore single-segment failures
                    pass
        except Exception:
            pass


    def _arc_points(self, p1, p2, num_points=20):
        """Tạo danh sách điểm trên cung tròn lớn từ p1 → p2, hỗ trợ bán kính khác nhau."""
        from math import acos, sin

        n1 = p1.norm()
        n2 = p2.norm()

        dot_val = max(-1.0, min(1.0, n1.dot(n2)))
        angle = acos(dot_val)
        sin_total = sin(angle)

        if sin_total == 0:
            return [p1 for _ in range(num_points + 1)]

        arc_points = []
        for i in range(num_points + 1):
            t = i / num_points

            # SLERP cho hướng
            part1 = sin((1 - t) * angle) / sin_total * n1
            part2 = sin(t * angle) / sin_total * n2
            direction = (part1 + part2).norm()

            # Nội suy tuyến tính cho độ dài (bán kính)
            radius = (1 - t) * p1.mag + t * p2.mag

            arc_points.append(direction * radius)

        return arc_points



    def _draw_route(self, route):
        # --- Kiểm tra route hợp lệ ---
        if not route or len(route) < 2:
            return

        valid_route = [idx for idx in route if 0 <= idx < len(self.nodes)]
        if len(valid_route) < 2:
            return

        self.route_indices = valid_route

        # --- Dọn sạch route cũ (an toàn) ---
        try:
            old_segments = getattr(self, 'route_segments', []) or []
            for seg in list(old_segments):
                try:
                    seg.visible = False
                    if hasattr(seg, 'clear'):
                        try: seg.clear()
                        except Exception: pass
                    # remove reference so GC can collect
                    try: del seg
                    except Exception: pass
                except Exception:
                    pass
            # reset container
            self.route_segments = []
            import gc; gc.collect()
        except Exception as e:
            print(f"⚠️ Lỗi khi xoá route cũ: {e}")

        # --- Tạo tuyến mới (tất cả curve ẩn trước, gán pos đầy đủ, rồi bật visible) ---
        try:
            new_segments = []
            for i in range(len(valid_route) - 1):
                idx_a = valid_route[i]
                idx_b = valid_route[i+1]
                p1 = self.nodes[idx_a].pos
                p2 = self.nodes[idx_b].pos
                arc = self._arc_points(p1, p2, num_points=30)

                seg = curve(color=color.red, radius=0.01, visible=False)
                # append ALL points (safer than seg.pos = arc on some VPython builds)
                try:
                    # append accepts list of positions in one call
                    seg.append(pos=arc)
                except Exception:
                    # fallback: append point-by-point
                    for pt in arc:
                        seg.append(pos=pt)
                seg.visible = True
                new_segments.append(seg)

            # assign and force one final render
            self.route_segments = new_segments
            rate(30)

        except Exception as e:
            print(f"❌ Lỗi vẽ tuyến: {e}")
            return

        # --- UI updates (giữ nguyên logic cũ) ---
        try:
            route_names = [self.node_labels[idx].text for idx in valid_route]
            route_path = " → ".join(route_names)
            delay_ms = (self.delay) if self.delay is not None else 0
            energy = self.energy if self.energy is not None else 0

            hist_entry = {
                "timestamp": time.strftime('%Y-%m-%d %H:%M:%S'),
                "path": route_path,
                "hops": len(valid_route),
                "delay_ms": f"{delay_ms:.2f} ms",
                "energy": f"{energy:.2f}"
            }
            self._route_history.insert(0, hist_entry)
            self._route_history = self._route_history[:10]
            try:
                self._update_html("route-history", self._format_route_history_html(), html=True)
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
        # increase period to reduce frequent server calls
        threading.Timer(8.0, self._auto_find_and_draw_route).start()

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
                 
        except Exception as e:
             print(f" Lỗi kết nối: {e}")

    def _toggle_node_labels(self, show=True):
        # Bật/tắt hiển thị tên node
        if hasattr(self, "labels_visible"):
            self.labels_visible = show
        else:
            self.labels_visible = True 

        for label_obj in self.node_labels:
            label_obj.visible = self.labels_visible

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

