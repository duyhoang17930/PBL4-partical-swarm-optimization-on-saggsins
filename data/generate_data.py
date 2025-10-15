import csv
import random

def generate_route_data(num_nodes=40, filename='generated_routes_extended.csv'):
    fieldnames = [
        'route_id','start_node','end_node','start_layer','end_layer','distance_normalized','distance_km',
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
                    'distance_normalized': round(random.uniform(0.3, 3.0), 2),
                    'distance_km': round(random.uniform(100.0, 3000.0), 1)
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

# Gọi hàm
generate_route_data()
