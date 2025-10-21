import numpy as np
from core.policy_pso import PolicyPSO  

class RoutingLogic:
    def __init__(self, sim):
        self.sim = sim
        self.policy_cache = {}

    def prepare_edges(self):
        """Chuẩn bị edges cho routing"""
        graph, edges = self.sim.build_graph(max_distance=5.0)
        adjustable_edges = [e for e, d in edges.items() if d["distance_normalized"] > 1.0]
        return edges, adjustable_edges
    
    def _build_adjacency_matrix(self, edges):
        """Build adjacency matrix từ edges"""
        nodes = set()
        for (u, v) in edges.keys():
            nodes.add(u)
            nodes.add(v)

        node_list = sorted(list(nodes))
        self.node_mapping = {node: idx for idx, node in enumerate(node_list)}
        self.reverse_mapping = {idx: node for idx, node in enumerate(node_list)}

        n = len(node_list)
        adj_matrix = np.zeros((n, n))
        for (u, v), weight in edges.items():
            i, j = self.node_mapping[u], self.node_mapping[v]
            adj_matrix[i][j] = weight["distance_normalized"]
            adj_matrix[j][i] = weight["distance_normalized"]
        return adj_matrix

    def _simulate_route_with_policy(self, policy_weights, start_node, dest_node, adj_matrix, edges):
        if start_node not in self.node_mapping:
            raise KeyError(f"Start node {start_node} not found in node_mapping: {list(self.node_mapping.keys())}")
        if dest_node not in self.node_mapping:
            raise KeyError(f"Dest node {dest_node} not found in node_mapping: {list(self.node_mapping.keys())}")
    
        current = self.node_mapping[start_node]
        dest = self.node_mapping[dest_node]
        visited = set()
        hop_count = 0
        max_hops = len(adj_matrix) + 5

        # Khởi tạo metrics với 20 đặc trưng
        metrics = {
            "distance_normalized": 0.0,
            "delay_ms": 0.0,
            "energy_consumption": 0.0,
            "bandwidth_mbps": 0.0,
            "network_load_percent": 0.0,
            "reliability_percent": 1.0,        # nhân dần
            "jitter_ms": 0.0,
            "elevation_angle_deg": 0.0,
            "doppler_shift_hz": 0.0,
            "layer_switches": 0.0,
            "packet_loss_percent": 0.0,
            "throughput_mbps": 0.0,
            "latency_variance_ms": 0.0,
            "signal_to_noise_db": 0.0,
            "path_stability_index": 0.0,
            "handover_count": 0.0,
            "encryption_overhead_ms": 0.0,
            "queue_delay_ms": 0.0,
            "collision_rate_percent": 0.0,
            "availability_percent": 1.0        # nhân dần
        }

        from core.functions import sph2cart
    
        def compute_euclidean_distance(node1_idx, node2_idx):
            layer1 = self.sim.node_layer_indices[node1_idx] 
            layer2 = self.sim.node_layer_indices[node2_idx]
            
            r1 = (6371.0 + [6400, 6300, 11000, 20000][layer1]) / 6371.0
            r2 = (6371.0 + [6400, 6300, 11000, 20000][layer2]) / 6371.0
            
            node1 = self.sim.nodes[node1_idx]
            node2 = self.sim.nodes[node2_idx]
            
            x1, y1, z1 = sph2cart(r1, node1.theta, node1.phi)
            x2, y2, z2 = sph2cart(r2, node2.theta, node2.phi)
            
            return np.sqrt((x1-x2)**2 + (y1-y2)**2 + (z1-z2)**2)

        while current != dest and hop_count < max_hops:
            visited.add(current)
            hop_count += 1

            state_distances = adj_matrix[current].copy()
            for v in visited:
                state_distances[v] = -1

            action_values = np.full(len(state_distances), -np.inf)
            for i, dist in enumerate(state_distances):
                if dist > 0:
                    u = self.reverse_mapping[current]
                    v = self.reverse_mapping[i]
                    edge_feat = edges.get((u, v)) or edges.get((v, u))
                    if edge_feat is None:
                        continue

                    feature_keys = [
                        "distance_normalized","delay_ms", "energy_consumption", "bandwidth_mbps", "network_load_percent",
                        "reliability_percent", "jitter_ms", "elevation_angle_deg", "doppler_shift_hz",
                        "layer_switches", "packet_loss_percent", "throughput_mbps", "latency_variance_ms",
                        "signal_to_noise_db", "path_stability_index", "handover_count",
                        "encryption_overhead_ms", "queue_delay_ms", "collision_rate_percent",
                        "availability_percent"
                    ]

                    features = np.array([edge_feat[k] for k in feature_keys], dtype=float)
                    features = np.pad(features, (0, len(policy_weights) - len(features)))
                    
                    candidate_to_dest = compute_euclidean_distance(v, dest_node)
                    current_to_dest = compute_euclidean_distance(self.reverse_mapping[current], dest_node)
                    distance_improvement = current_to_dest - candidate_to_dest
                    
                    policy_value = np.dot(features, policy_weights)
                    distance_bonus = distance_improvement * 50.0

                    action_values[i] = policy_value + distance_bonus

            if np.all(action_values == -np.inf):
                return None  # dead end

            next_hop = np.argmax(action_values)
            if adj_matrix[current, next_hop] == 0:
                return None

            u = self.reverse_mapping[current]
            v = self.reverse_mapping[next_hop]

            if (u, v) not in edges:
                return None

            edge_feat = edges[(u, v)]

            if hop_count > 5:
            # Thêm penalty vào metrics
                metrics["delay_ms"] += hop_count * 50  # Penalty cho mỗi hop thừa
                metrics["energy_consumption"] += hop_count * 50

            # --- Cộng dồn tất cả đặc trưng ---
            metrics["distance_normalized"] += edge_feat["distance_normalized"]
            metrics["delay_ms"] += edge_feat["delay_ms"]
            metrics["energy_consumption"] += edge_feat["energy_consumption"]
            metrics["bandwidth_mbps"] += edge_feat["bandwidth_mbps"]
            metrics["network_load_percent"] += edge_feat["network_load_percent"]
            metrics["jitter_ms"] += edge_feat["jitter_ms"]
            metrics["elevation_angle_deg"] += edge_feat["elevation_angle_deg"]
            metrics["doppler_shift_hz"] += edge_feat["doppler_shift_hz"]
            metrics["layer_switches"] += edge_feat["layer_switches"]
            metrics["packet_loss_percent"] += edge_feat["packet_loss_percent"]
            metrics["throughput_mbps"] += edge_feat["throughput_mbps"]
            metrics["latency_variance_ms"] += edge_feat["latency_variance_ms"]
            metrics["signal_to_noise_db"] += edge_feat["signal_to_noise_db"]
            metrics["path_stability_index"] += edge_feat["path_stability_index"]
            metrics["handover_count"] += edge_feat["handover_count"]
            metrics["encryption_overhead_ms"] += edge_feat["encryption_overhead_ms"]
            metrics["queue_delay_ms"] += edge_feat["queue_delay_ms"]
            metrics["collision_rate_percent"] += edge_feat["collision_rate_percent"]

            # reliability và availability thì nhân dần (xác suất tích lũy)
            metrics["reliability_percent"] *= (edge_feat["reliability_percent"] / 100.0)
            metrics["availability_percent"] *= (edge_feat["availability_percent"] / 100.0)

            current = next_hop

        return metrics if current == dest else None



    def train_policy(self, edges, adjustable_edges, start_idx, end_idx, epochs=100, num_particles=50):
        cache_key = (start_idx, end_idx)
        if cache_key in self.policy_cache:
            return self.policy_cache[cache_key]

        adj_matrix = self._build_adjacency_matrix(edges)

        n_features = 20  

        def fitness(policy_weights):
            metrics = self._simulate_route_with_policy(policy_weights, start_idx, end_idx, adj_matrix, edges)
            if metrics is None:
                return 1e6  # không tìm được đường đi → phạt nặng
            
            route = self.route_with_policy(edges, policy_weights, start_idx, end_idx)
            path_length = len(route) if route else 100
            
            if path_length > 8:  # Nếu route dài hơn 8 nodes
                length_penalty = (path_length - 8) * 200.0
            else:
                length_penalty = 0.0
            # Weighted sum cost (tùy ý chỉnh hệ số α, β,…)
            cost = (
                100.0 * metrics["distance_normalized"] +
                length_penalty +
                0.1 * metrics["delay_ms"] +
                0.05 * metrics["energy_consumption"] +
                0.02 * metrics["jitter_ms"] +
                0.03 * metrics["packet_loss_percent"] +
                0.02 * metrics["queue_delay_ms"] +
                0.02 * metrics["collision_rate_percent"] +
                0.05 * metrics["latency_variance_ms"] +
                0.05 * metrics["encryption_overhead_ms"] +
                0.05 * metrics["handover_count"] +
                0.03 * metrics["layer_switches"] +
                0.03 * metrics["network_load_percent"] +
                0.01 * metrics["elevation_angle_deg"] +         
                0.01 * metrics["doppler_shift_hz"] +            
                -0.2 * metrics["throughput_mbps"] 
                -0.1 * metrics["bandwidth_mbps"] 
                -0.3 * metrics["signal_to_noise_db"] 
                -0.5 * metrics["path_stability_index"] 
                -1 * metrics["reliability_percent"] 
                -1 * metrics["availability_percent"]
            )

            return cost


        # Khởi tạo PSO
        pso = PolicyPSO(num_particles=num_particles, dim=n_features)
        pso.initialize(n_features)

        # Tối ưu trong epochs vòng lặp
        best_weights = pso.optimize(fitness, iterations=epochs)

        # Lưu vào cache
        self.policy_cache[cache_key] = best_weights
        return best_weights


    def route_with_policy(self, edges, policy_weights, start_idx, end_idx):
        """Tìm đường đi theo policy đã huấn luyện, dùng distance random + metrics từ file"""
        adj_matrix = self._build_adjacency_matrix(edges)
        
        # THÊM: Tính khoảng cách Euclidean trực tiếp đến đích cho tất cả nodes
        def compute_euclidean_distance(node1_idx, node2_idx):
            """Tính khoảng cách Euclidean giữa 2 nodes"""
            from core.functions import sph2cart
            
            # Lấy thông tin layer và tọa độ
            layer1 = self.sim.node_layer_indices[node1_idx] 
            layer2 = self.sim.node_layer_indices[node2_idx]
            
            r1 = (6371.0 + [6400, 6300, 11000, 20000][layer1]) / 6371.0
            r2 = (6371.0 + [6400, 6300, 11000, 20000][layer2]) / 6371.0
            
            node1 = self.sim.nodes[node1_idx]
            node2 = self.sim.nodes[node2_idx]
            
            x1, y1, z1 = sph2cart(r1, node1.theta, node1.phi)
            x2, y2, z2 = sph2cart(r2, node2.theta, node2.phi)
            
            return np.sqrt((x1-x2)**2 + (y1-y2)**2 + (z1-z2)**2)
        
        current = self.node_mapping[start_idx]
        dest = self.node_mapping[end_idx]
        visited = set()
        path = [start_idx]
        max_hops = 15  # Giảm max_hops để tránh route quá dài
        hop_count = 0
        
        # Tính khoảng cách ban đầu đến đích
        prev_distance_to_dest = compute_euclidean_distance(start_idx, end_idx)
        stuck_count = 0

        while current != dest and hop_count < max_hops:
            visited.add(current)
            hop_count += 1

            # Tính khoảng cách hiện tại đến đích
            current_node_original = self.reverse_mapping[current]
            current_distance_to_dest = compute_euclidean_distance(current_node_original, end_idx)
            
            # Kiểm tra stuck
            if current_distance_to_dest >= prev_distance_to_dest * 0.95:  # cho phép sai số nhỏ
                stuck_count += 1
                if stuck_count > 3:
                    print(f"Route stuck at node {current_node_original}, distance to dest: {current_distance_to_dest:.3f}")
                    break
            else:
                stuck_count = 0
                
            prev_distance_to_dest = current_distance_to_dest

            state_distances = adj_matrix[current].copy()
            for v in visited:
                state_distances[v] = -1

            action_values = np.full(len(state_distances), -np.inf)
            best_distance_reduction = -1
            
            for i, dist in enumerate(state_distances):
                if dist > 0:
                    u = self.reverse_mapping[current]
                    v = self.reverse_mapping[i]
                    edge_data = edges.get((u, v)) or edges.get((v, u))
                    if edge_data is None:
                        continue

                    feature_keys = [
                        "delay_ms", "energy_consumption", "bandwidth_mbps", "network_load_percent",
                        "reliability_percent", "jitter_ms", "elevation_angle_deg", "doppler_shift_hz",
                        "layer_switches", "packet_loss_percent", "throughput_mbps", "latency_variance_ms",
                        "signal_to_noise_db", "path_stability_index", "handover_count",
                        "encryption_overhead_ms", "queue_delay_ms", "collision_rate_percent",
                        "availability_percent"
                    ]

                    features = np.array([edge_data[k] for k in feature_keys], dtype=float)
                    features = np.pad(features, (0, len(policy_weights) - len(features)))
                    
                    # Tính khoảng cách từ node candidate đến đích
                    candidate_to_dest = compute_euclidean_distance(v, end_idx)
                    distance_reduction = current_distance_to_dest - candidate_to_dest
                    
                    if distance_reduction > best_distance_reduction:
                        best_distance_reduction = distance_reduction

                    # Policy value với bonus cho nodes gần đích hơn
                    policy_value = np.dot(features, policy_weights)
                    distance_bonus = distance_reduction * 100.0  # thưởng cho nodes tiến gần đích
                    
                    action_values[i] = policy_value + distance_bonus

            # Nếu không có action nào tốt, chọn node gần đích nhất
            if np.all(action_values == -np.inf) or best_distance_reduction <= 0:
                print(f"No good action found, trying greedy approach...")
                best_next = None
                best_dist_to_dest = np.inf
                
                for i, dist in enumerate(state_distances):
                    if dist > 0:
                        candidate_node = self.reverse_mapping[i]
                        dist_to_dest = compute_euclidean_distance(candidate_node, end_idx)
                        if dist_to_dest < best_dist_to_dest:
                            best_dist_to_dest = dist_to_dest
                            best_next = i
                
                if best_next is not None:
                    next_hop_matrix_idx = best_next
                else:
                    break
            else:
                next_hop_matrix_idx = np.argmax(action_values)

            if adj_matrix[current, next_hop_matrix_idx] == 0:
                break

            next_hop_original = self.reverse_mapping[next_hop_matrix_idx]
            path.append(next_hop_original)
            current = next_hop_matrix_idx

        print(f"Route found: {path}, length: {len(path)}")
        return path if current == dest else []

    def compute_metrics(self, route, edges):
        total_delay = 0.0
        total_energy = 0.0

        for i in range(len(route) - 1):
            u = route[i]
            v = route[i + 1]
            edge = edges.get((u, v)) or edges.get((v, u))
            if edge:
                d = edge.get("delay_ms", 0.0)
                e = edge.get("energy_consumption", 0.0)
                print(f"[DEBUG] edge {u}->{v}: delay_ms={d}, energy={e}")
                total_delay += d
                total_energy += e
            else:
                print(f"[WARNING] Không tìm thấy cạnh giữa {u} và {v}")

        return total_delay/100, total_energy/10

