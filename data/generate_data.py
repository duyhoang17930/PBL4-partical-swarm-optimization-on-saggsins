import csv
import random
import math
from vpython import vector

def generate_route_data(num_nodes=40, filename='data/generated_routes_extended.csv'):
    fieldnames = [
        'route_id','start_node','end_node','start_layer','end_layer',
        'delay_ms','energy_consumption','bandwidth_mbps','network_load_percent','reliability_percent',
        'jitter_ms','elevation_angle_deg','doppler_shift_hz','layer_switches','packet_loss_percent',
        'throughput_mbps','latency_variance_ms','signal_to_noise_db','path_stability_index','handover_count',
        'encryption_overhead_ms','queue_delay_ms','collision_rate_percent','availability_percent'
    ]

    # Gán layer ngẫu nhiên cho từng node
    node_layers = {node: random.randint(0, 3) for node in range(num_nodes)}

    with open(filename, mode='w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        route_id = 1
        for start_node in range(num_nodes):
            for end_node in range(start_node + 1, num_nodes):
                start_layer = node_layers[start_node]
                end_layer = node_layers[end_node]
                layer_switches = abs(end_layer - start_layer)

                # Sinh đặc trưng ngẫu nhiên
                base_row = {
                    'delay_ms': round(random.uniform(1.0, 15.0), 3),
                    'energy_consumption': round(random.uniform(20.0, 300.0), 1),
                    'bandwidth_mbps': round(random.uniform(50.0, 150.0), 1),
                    'network_load_percent': round(random.uniform(20.0, 95.0), 1),
                    'reliability_percent': round(random.uniform(85.0, 99.9), 1),
                    'jitter_ms': round(random.uniform(0.05, 1.0), 2),
                    'elevation_angle_deg': round(random.uniform(10.0, 60.0), 1),
                    'doppler_shift_hz': round(random.uniform(100.0, 800.0), 1),
                    'layer_switches': layer_switches,
                    'packet_loss_percent': round(random.uniform(0.5, 5.0), 2),
                    'throughput_mbps': round(random.uniform(30.0, 120.0), 2),
                    'latency_variance_ms': round(random.uniform(0.05, 2.0), 3),
                    'signal_to_noise_db': round(random.uniform(10.0, 30.0), 1),
                    'path_stability_index': round(random.uniform(0.7, 1.0), 3),
                    'handover_count': random.randint(0, 5),
                    'encryption_overhead_ms': round(random.uniform(0.1, 1.5), 3),
                    'queue_delay_ms': round(random.uniform(1.0, 5.0), 3),
                    'collision_rate_percent': round(random.uniform(1.0, 10.0), 2),
                    'availability_percent': round(random.uniform(90.0, 99.9), 2),
                }

                # Chiều thuận
                row_forward = {
                    'route_id': route_id,
                    'start_node': start_node,
                    'end_node': end_node,
                    'start_layer': start_layer,
                    'end_layer': end_layer,
                    **base_row
                }
                writer.writerow(row_forward)
                route_id += 1

                # Chiều ngược
                row_reverse = {
                    'route_id': route_id,
                    'start_node': end_node,
                    'end_node': start_node,
                    'start_layer': end_layer,
                    'end_layer': start_layer,
                    **base_row
                }
                writer.writerow(row_reverse)
                route_id += 1

    print(f"✅ Đã sinh {route_id - 1} tuyến đường hai chiều vào file '{filename}'")

    # --- Mới: sinh và lưu nodes_data.csv ---
    # filepath and headers
    nodes_filename = 'data/nodes_data.csv'
    node_fieldnames = ['node_index', 'theta', 'phi', 'dtheta_dt', 'dphi_dt', 'color', 'name', 'layer']

    LAYER_COLORS = ["tab:blue", "tab:green", "tab:orange", "tab:red"]
    LAYER_COLORS = [
        (0.121, 0.466, 0.705),  # blue
        (0.172, 0.627, 0.172),  # green
        (1.000, 0.498, 0.054),  # orange
        (0.839, 0.152, 0.156)   # red
    ]
    BASE_ANGULAR_SPEED = [0.06, 0.06, 0.01, 0.01]

    # Danh sách tên đặc trưng cho từng tầng
    SEA_NAMES = ["Poseidon", "Neptune", "Coral", "Aqua", "Wave", "Marlin", "Siren", "Kraken"]
    GROUND_NAMES = ["Hanoi", "Berlin", "Oasis", "Delta", "Phoenix", "Canyon", "Echo", "Terra"]
    UAV_NAMES = ["Falcon", "Eagle", "Raven", "Swift", "DroneX", "Hawk", "Viper", "Winglet"]
    SPACE_NAMES = ["Orion", "Nova", "Vega", "Apollo", "Cosmos", "Luna", "Kepler", "Andromeda"]

    LAYER_NAME_POOLS = [SEA_NAMES, GROUND_NAMES, UAV_NAMES, SPACE_NAMES]

    layer_counters = {0: 0, 1: 0, 2: 0, 3: 0}

    with open(nodes_filename, mode='w', newline='', encoding='utf-8') as nf:
        nwriter = csv.DictWriter(nf, fieldnames=node_fieldnames)
        nwriter.writeheader()

        for node_idx in range(num_nodes):
            layer = node_layers[node_idx]

            # phân bố ngẫu nhiên trên mặt cầu
            theta = random.random() * 2 * math.pi
            u = random.uniform(-1, 1)
            phi = math.acos(u)

            # vận tốc góc tương ứng tầng + chút nhiễu
            dtheta_dt = BASE_ANGULAR_SPEED[layer] * (1.0 + random.uniform(-0.02, 0.02))
            dphi_dt = BASE_ANGULAR_SPEED[layer] * 0.05 * random.uniform(-1, 1)
            rgb = LAYER_COLORS[layer % len(LAYER_COLORS)]
            color = f"{rgb[0]:.3f},{rgb[1]:.3f},{rgb[2]:.3f}"

            # Sinh tên cụ thể
            layer_counters[layer] += 1
            base_name = random.choice(LAYER_NAME_POOLS[layer])
            suffix = random.choice(["", f"-{layer_counters[layer]}", f"-{random.randint(1,99)}"])
            name = f"{base_name}{suffix}"

            nwriter.writerow({
                'node_index': node_idx,
                'theta': round(theta, 6),
                'phi': round(phi, 6),
                'dtheta_dt': round(dtheta_dt, 6),
                'dphi_dt': round(dphi_dt, 6),
                'color': color,
                'name': name,
                'layer': layer
            })

    print(f"✅ Đã sinh {num_nodes} node vào file '{nodes_filename}'!")

# Gọi hàm
generate_route_data()
