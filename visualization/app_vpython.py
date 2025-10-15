from vpython import sphere, vector, color, curve, button, scene, label, menu
import requests
import threading
import time
import numpy as np
from sagsins import EARTH_RADIUS_KM
import socketio

class VPythonApp:
    def __init__(self):
        self.nodes = []  # Danh sách các node (VPython sphere)
        self.node_labels = []  # Danh sách các label cho node
        self.route_curve = None  # Đường nối tuyến đường tối ưu
        self.running = True
        self.start_idx = None  # Điểm bắt đầu
        self.end_idx = None  # Điểm kết thúc
        self.delay = None  # Độ trễ của tuyến đường
        self.energy = None  # Năng lượng của tuyến đường
        self.route_segments = []  # Danh sách các đoạn tuyến đã vẽ
        self.websocket_client = None
        self.use_websocket = True  # Flag để chọn WebSocket hoặc HTTP

        # Đặt kích thước cửa sổ gần full màn hình
        scene.width = 1450
        scene.height = 600
        scene.background = color.black  # Đặt nền màu đen để dễ nhìn

        # Tạo các đối tượng cơ bản
        self._create_earth()
        self._create_controls()
        self._sync_state_thread()

    def _create_earth(self):
        # Tạo quả cầu Trái Đất
        sphere(pos=vector(0, 0, 0), radius=2,texture="earth.png",opacity=0.8)

        # Vẽ các vòng tròn đại diện cho quỹ đạo của các tầng
        for i, alt in enumerate([6400, 6300, 11000, 20000]):  # LAYER_ALT_KM
            r = (EARTH_RADIUS_KM + alt) / EARTH_RADIUS_KM  # Bán kính quỹ đạo
            theta = np.linspace(0, 2 * np.pi, 100)  # Góc theta từ 0 đến 2π
            x = r * np.cos(theta)
            y = r * np.sin(theta)
            z = np.zeros_like(theta)  # Quỹ đạo nằm trên mặt phẳng x-y
            curve(pos=[vector(x[i], y[i], z[i]) for i in range(len(theta))], color=color.white, radius=0.01)

    def _create_controls(self):
        # Đặt các nút bên dưới giao diện
        scene.append_to_caption("\n")  # Dòng trống để căn chỉnh
        scene.append_to_caption("Tìm tuyến tối ưu: ")
        button(text="Tìm tuyến tối ưu", bind=self._on_find_route)
        scene.append_to_caption("  ")  # Khoảng cách giữa các nút
        button(text="Thoát", bind=self._on_exit)
        scene.append_to_caption("  ")  # Khoảng cách giữa các nút
        button(text="Bật/Tắt tên node", bind=self._toggle_node_labels)
        scene.append_to_caption("\n\n")  # Dòng trống để căn chỉnh

        # Menu chọn điểm bắt đầu và kết thúc
        scene.append_to_caption("Chọn điểm bắt đầu: ")
        self.start_menu = menu(choices=["Chọn điểm bắt đầu"], bind=self._on_select_start)
        scene.append_to_caption("  ")  # Khoảng cách giữa các menu
        scene.append_to_caption("Chọn điểm kết thúc: ")
        self.end_menu = menu(choices=["Chọn điểm kết thúc"], bind=self._on_select_end)
        scene.append_to_caption("\n\n")  # Dòng trống để căn chỉnh

    def _toggle_node_labels(self):
        # Bật/tắt hiển thị tên node
        if hasattr(self, "labels_visible"):
            self.labels_visible = not self.labels_visible
        else:
            self.labels_visible = False  # Mặc định là hiển thị

        for label_obj in self.node_labels:
            label_obj.visible = self.labels_visible

    def _on_select_start(self, m):
        choice = m.selected
        if choice != "Chọn điểm bắt đầu":
            self.start_idx = int(choice.split(":")[0])

    def _on_select_end(self, m):
        choice = m.selected
        if choice != "Chọn điểm kết thúc":
            self.end_idx = int(choice.split(":")[0])


    def _on_find_route(self):
        # Gửi yêu cầu tìm tuyến đường tối ưu
        if self.start_idx is None or self.end_idx is None:
            print("Vui lòng chọn cả điểm bắt đầu và điểm kết thúc.")
            return
        self.find_route(self.start_idx, self.end_idx)

    def _on_exit(self):
        # Dừng ứng dụng
        self.running = False

    def _sync_state_thread(self):
        # Chạy luồng đồng bộ trạng thái node từ server
        threading.Thread(target=self._sync_state, daemon=True).start()

    def _init_websocket(self):
        """Khởi tạo WebSocket client"""
        try:
            self.websocket_client = socketio.Client()
            
            @self.websocket_client.event
            def connect():
                print("WebSocket: Kết nối thành công!")
            
            @self.websocket_client.event
            def disconnect():
                print("WebSocket: Ngắt kết nối!")
            
            @self.websocket_client.event
            def initial_state(data):
                nodes = data['nodes']
                self._update_nodes(nodes)
                print(f"WebSocket: Nhận trạng thái ban đầu - {len(nodes)} nodes")
            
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
                    print("WebSocket: Không tìm thấy tuyến đường hợp lệ")
            
            # Kết nối đến server
            self.websocket_client.connect('http://127.0.0.1:5000')
            return True
            
        except Exception as e:
            print(f"WebSocket init error: {e}")
            return False

    def _sync_state(self):
        # Thử khởi tạo WebSocket nếu chưa có
        if self.use_websocket and not self.websocket_client:
            websocket_success = self._init_websocket()
            if not websocket_success:
                print("Fallback to HTTP polling")
                self.use_websocket = False
        
        # Nếu dùng WebSocket, không cần polling
        if self.use_websocket and self.websocket_client and self.websocket_client.connected:
            print("Sử dụng WebSocket real-time updates")
            # WebSocket sẽ tự động update qua events, không cần polling
            while self.running:
                time.sleep(5.0)  # Chỉ sleep để giữ thread alive
            return
        
        # Fallback to HTTP polling (existing code)
        last_server_check = 0
        server_check_interval = 5.0
        
        while self.running:
            try:
                current_time = time.time()
                
                if current_time - last_server_check >= server_check_interval:
                    server_status = self._check_learning_server()
                    self._update_server_status(server_status)
                    last_server_check = current_time
                    
                    if not server_status:
                        try:
                            resp = requests.get('http://127.0.0.1:5000/state', timeout=2)
                            if resp.status_code == 200:
                                data = resp.json()
                                nodes = data.get('nodes', [])
                                self._update_nodes(nodes)
                        except:
                            pass
                    else:
                        self._create_simulation_nodes()

                # Cập nhật lại tuyến đường nếu đang có
                if hasattr(self, "route_indices") and self.route_indices:
                    try:
                        # Xóa các đoạn tuyến cũ
                        for seg in self.route_segments:
                            seg.visible = False
                        self.route_segments.clear()

                        # Vẽ lại các đoạn tuyến mới
                        for i in range(len(self.route_indices) - 1):
                            idx1 = self.route_indices[i]
                            idx2 = self.route_indices[i + 1]
                            p1 = vector(nodes[idx1]['x'], nodes[idx1]['y'], nodes[idx1]['z'])
                            p2 = vector(nodes[idx2]['x'], nodes[idx2]['y'], nodes[idx2]['z'])
                            seg = curve(pos=[p1, p2], color=color.red, radius=0.02)
                            self.route_segments.append(seg)
                    except Exception as e:
                        print(f"Lỗi khi cập nhật lại tuyến đường: {e}")

            except Exception as e:
                if self.running:
                    print(f"Lỗi khi đồng bộ trạng thái: {e}")
                    
            time.sleep(2.0)

    def _update_nodes(self, nodes):
        # Cập nhật vị trí các node
        if len(self.nodes) != len(nodes):
            # Tạo lại các node nếu số lượng thay đổi
            for obj in self.nodes + self.node_labels:
                obj.visible = False
            self.nodes = []
            self.node_labels = []
            self.start_menu.choices = ["Chọn điểm bắt đầu"]
            self.end_menu.choices = ["Chọn điểm kết thúc"]
            for n in nodes:
                node = sphere(pos=vector(n['x'], n['y'], n['z']), radius=0.05, color=color.green)
                label_obj = label(pos=node.pos, text=n['name'], xoffset=10, yoffset=10, height=10, box=False)
                self.nodes.append(node)
                self.node_labels.append(label_obj)
                self.start_menu.choices.append(f"{n['idx']}: {n['name']}")
                self.end_menu.choices.append(f"{n['idx']}: {n['name']}")
        else:
            # Cập nhật vị trí các node hiện có
            for i, n in enumerate(nodes):
                self.nodes[i].pos = vector(n['x'], n['y'], n['z'])
                self.node_labels[i].pos = self.nodes[i].pos

    def _draw_route(self, route):
        if not route or len(route) < 2:
            print("Không có tuyến đường để vẽ.")
            return

        valid_route = [idx for idx in route if 0 <= idx < len(self.nodes)]
        if len(valid_route) < 2:
            print("Tuyến đường không hợp lệ hoặc thiếu node.")
            return

        self.route_indices = valid_route

        # Xóa các đoạn tuyến cũ
        for seg in self.route_segments:
            seg.visible = False
        self.route_segments.clear()

        try:
            for i in range(len(valid_route) - 1):
                p1 = self.nodes[valid_route[i]].pos
                p2 = self.nodes[valid_route[i + 1]].pos
                seg = curve(pos=[p1, p2], color=color.red, radius=0.02)
                self.route_segments.append(seg)
            print(f"Vẽ tuyến đường với các điểm: {[self.nodes[idx].pos for idx in valid_route]}")
        except Exception as e:
            print(f"Lỗi khi vẽ tuyến đường: {e}")
            return

        # Hiển thị thông tin tuyến đường
        if hasattr(self, "route_info_label"):
            self.route_info_label.visible = False

        try:
            route_text = " → ".join([self.node_labels[idx].text for idx in valid_route])
            delay = self.delay if self.delay is not None else 0.0
            energy = self.energy if self.energy is not None else 0.0
            info_text = f"Tuyến: {route_text}\nĐộ trễ: {delay:.6f} s\nNăng lượng: {energy:.2f}"
            self.route_info_label = label(
                pos=vector(-5, -2, 0),
                text=info_text,
                xoffset=0,
                yoffset=0,
                height=12,
                box=True,
                line=False,
                opacity=0.5
            )
            print(f"Thông tin tuyến đường: {info_text}")
        except Exception as e:
            print(f"Lỗi khi hiển thị thông tin tuyến đường: {e}")

    def _auto_find_and_draw_route(self):
        if not self.running:
            return
        if self.start_idx is not None and self.end_idx is not None:
            self.find_route(self.start_idx, self.end_idx)
        threading.Timer(3.0, self._auto_find_and_draw_route).start()

    def find_route(self, start_idx, end_idx):
        # Gửi yêu cầu tìm tuyến đường tối ưu
        try:
            # Thử WebSocket trước
            if (self.use_websocket and self.websocket_client and 
                self.websocket_client.connected):
                self.websocket_client.emit('request_route', {
                    'start_idx': start_idx,
                    'end_idx': end_idx
                })
                return
            
            # Fallback to HTTP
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
                    print("Fallback server: Không tìm thấy tuyến đường hợp lệ")
            else:
                print(f"Fallback server error: {resp.status_code}")
                
        except Exception as e:
            print(f"Lỗi kết nối fallback server: {e}")

    def run(self):
        # Vòng lặp chính của VPython
        self._auto_find_and_draw_route()  # Bắt đầu tự động tìm và vẽ tuyến đường
        while self.running:
            pass  # VPython tự xử lý vòng lặp đồ họa
        print("Ứng dụng đã dừng.")

    def stop(self):
        self.running = False
        self._close_learning_connection()
        
        # Đóng WebSocket connection
        if self.websocket_client and self.websocket_client.connected:
            self.websocket_client.disconnect()
        
        print("Ứng dụng đã dừng.")


