from vpython import sphere, vector, color, curve, button, scene, label, menu, wtext, rate
import requests
import threading
import time
import numpy as np
from server.sagsins import EARTH_RADIUS_KM
from visualization.static import _setup_layout
import socketio
import os
import json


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

        # file-watch state for route_results.json
        self._results_path = r"d:\Python\PBL4\data\route_results.json"
        self._last_results_mtime = 0
        self._last_results_request_id = None

        # Tạo layout với 2 panels
        _setup_layout(self,scene)
        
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

    def _init_websocket(self):
        try:
            self.websocket_client = socketio.Client()
            
            @self.websocket_client.event
            def connect():
                print(" WebSocket: Kết nối thành công!")
                self._update_html("connection-type", "WebSocket ")
            
            @self.websocket_client.event
            def disconnect():
                print(" WebSocket: Ngắt kết nối!")
                self._update_html("connection-type", "Disconnected ")
            
            @self.websocket_client.event
            def initial_state(data):
                nodes = data['nodes']
                self._update_nodes(nodes)
                print(f"📡 WebSocket: Nhận {len(nodes)} nodes")
            
            @self.websocket_client.event
            def position_update(data):
                nodes = data['nodes']
                self._update_nodes(nodes)
            
            @self.websocket_client.event
            def route_response(data):
                route = data['route']
                self.delay = data['delay']
                self.energy = data['energy']
                
                if route and len(route) >= 2:
                    self._draw_route(route)
                else:
                    print(" Không tìm thấy tuyến đường")
            
            self.websocket_client.connect('http://127.0.0.1:5000')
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
        """Continuously watch the results file and draw a new route when it gets updated by the server."""
        while self.running:
            try:
                if os.path.exists(self._results_path):
                    mtime = os.path.getmtime(self._results_path)
                    if mtime != self._last_results_mtime:
                        self._last_results_mtime = mtime
                        try:
                            with open(self._results_path, 'r', encoding='utf-8') as f:
                                payload = json.load(f)
                        except Exception as e:
                            # transient read error; skip this cycle
                            print(f" Warning: failed to read results file: {e}")
                            time.sleep(0.5)
                            continue

                        req_id = payload.get('request_id')
                        # Only act on new request_id to avoid redrawing same route
                        if req_id != self._last_results_request_id:
                            self._last_results_request_id = req_id
                            route = payload.get('route', [])
                            # update delay/energy if present
                            try:
                                self.delay = payload.get('delay', self.delay)
                                self.energy = payload.get('energy', self.energy)
                            except:
                                pass
                            # Draw if valid route
                            if route and isinstance(route, (list, tuple)) and len(route) >= 2:
                                try:
                                    self._draw_route(route)
                                except Exception as e:
                                    print(f" Error drawing route from file: {e}")
            except Exception:
                # ignore watcher errors, keep loop running
                pass
            # poll interval: short so UI updates quickly when server writes file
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
            # don't fail the node update if refreshing route positions has an issue
            pass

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
                self.websocket_client.emit('request_route', {
                    'start_idx': start_idx,
                    'end_idx': end_idx
                })
                return
            
            url = 'http://127.0.0.1:5000/route'
            payload = {'start_idx': start_idx, 'end_idx': end_idx}
            resp = requests.post(url, json=payload, timeout=10)
            
            if resp.status_code == 200:
                data = resp.json()
                route = data.get('route', [])
                self.delay = data.get('delay', 0)
                self.energy = data.get('energy', 0)
                
                if route and len(route) >= 2:
                    self._draw_route(route)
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