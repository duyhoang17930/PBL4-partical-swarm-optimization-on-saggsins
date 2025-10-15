import csv
import numpy as np
import pandas as pd
from node import Node
from functions import sph2cart

EARTH_RADIUS_KM = 6371.0
LAYER_ALT_KM = [6400, 6300, 11000, 20000]
LAYER_COLORS = ["tab:blue", "tab:green", "tab:orange", "tab:red"]
BASE_ANGULAR_SPEED = [0.06, 0.06, 0.01, 0.01]  # tốc độ thực tế hơn cho các tầng

class SAGSINsSim:
    def __init__(self):
        self.nodes = []
        self.node_layer_indices = []
        self.points_per_layer = [0, 0, 0, 0]  # sea, ground, uav, space
        layer_nodes = [set() for _ in range(4)] 

        with open("generated_routes_extended.csv", mode='r', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            for row in reader:
                start_node = int(row['start_node'])
                end_node = int(row['end_node'])
                start_layer = int(row['start_layer'])
                end_layer = int(row['end_layer'])

                layer_nodes[start_layer].add(start_node)
                layer_nodes[end_layer].add(end_node)

        self.points_per_layer = [len(nodes) for nodes in layer_nodes]

        for i, alt in enumerate(LAYER_ALT_KM):
            r = (EARTH_RADIUS_KM + alt) / EARTH_RADIUS_KM
            color = LAYER_COLORS[i % len(LAYER_COLORS)]
            n = self.points_per_layer[i]
            for k in range(n):
                theta = 2 * np.pi * k / max(1, n)
                u = np.random.uniform(-1, 1)
                phi = np.arccos(u)
                dtheta_dt = BASE_ANGULAR_SPEED[i]  # tốc độ quay khác nhau cho từng tầng
                layer_names = ["sea", "ground", "uav", "space"]
                name = f"{layer_names[i]}-{k + 1}"
                self.nodes.append(Node(theta, phi, dtheta_dt, color, name=name))
                self.node_layer_indices.append(i)

        graph, edges = self.build_graph(max_distance=5.0)
        self.graph = graph
        self.edges = edges

    def build_graph(self, max_distance=5.0):
        df = pd.read_csv("generated_routes_extended.csv")
        graph = {}
        edges = {}

        for i, a in enumerate(self.nodes):
            layer_idx_a = self.node_layer_indices[i]
            r_a = (EARTH_RADIUS_KM + LAYER_ALT_KM[layer_idx_a]) / EARTH_RADIUS_KM
            xa, ya, za = sph2cart(r_a, a.theta, a.phi)

            for j, b in enumerate(self.nodes):
                if i == j:
                    continue

                layer_idx_b = self.node_layer_indices[j]
                r_b = (EARTH_RADIUS_KM + LAYER_ALT_KM[layer_idx_b]) / EARTH_RADIUS_KM
                xb, yb, zb = sph2cart(r_b, b.theta, b.phi)

                # tính khoảng cách Euclidean
                dist = np.linalg.norm([xa - xb, ya - yb, za - zb])

                if dist <= max_distance:
                    # tìm hàng tương ứng trong CSV (start_node=i, end_node=j)
                    row = df[(df["start_node"] == i) & (df["end_node"] == j)]
                    if row.empty:
                        continue  # nếu không có dữ liệu thì bỏ qua

                    row = row.iloc[0]  # lấy dòng đầu

                    edge_features = {
                        "distance_normalized": dist,  # random sinh như cũ
                        "delay_ms": row["delay_ms"],
                        "energy_consumption": row["energy_consumption"],
                        "bandwidth_mbps": row["bandwidth_mbps"],
                        "network_load_percent": row["network_load_percent"],
                        "reliability_percent": row["reliability_percent"],
                        "jitter_ms": row["jitter_ms"],
                        "elevation_angle_deg": row["elevation_angle_deg"],
                        "doppler_shift_hz": row["doppler_shift_hz"],
                        "layer_switches": row["layer_switches"],
                        "packet_loss_percent": row["packet_loss_percent"],
                        "throughput_mbps": row["throughput_mbps"],
                        "latency_variance_ms": row["latency_variance_ms"],
                        "signal_to_noise_db": row["signal_to_noise_db"],
                        "path_stability_index": row["path_stability_index"],
                        "handover_count": row["handover_count"],
                        "encryption_overhead_ms": row["encryption_overhead_ms"],
                        "queue_delay_ms": row["queue_delay_ms"],
                        "collision_rate_percent": row["collision_rate_percent"],
                        "availability_percent": row["availability_percent"],
                    }

                    graph.setdefault(i, []).append((j, edge_features))
                    edges[(i, j)] = edge_features

        return graph, edges

    def step(self, dt):
        for node in self.nodes:
            node.theta = (node.theta + node.dtheta_dt * dt) % (2 * np.pi)
            # phi giữ nguyên, mỗi node có phi riêng biệt

    def positions(self):
        pts = []
        for idx, node in enumerate(self.nodes):
            layer_idx = self.node_layer_indices[idx]
            r = (EARTH_RADIUS_KM + LAYER_ALT_KM[layer_idx]) / EARTH_RADIUS_KM
            x, y, z = sph2cart(r, node.theta, node.phi)
            pts.append((x, y, z, node.color))
        return pts

