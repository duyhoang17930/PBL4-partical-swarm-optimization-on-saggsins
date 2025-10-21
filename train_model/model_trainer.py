import pickle
import os
from datetime import datetime

import numpy as np
from server.sagsins import SAGSINsSim  # type: ignore
from core.app_logic import RoutingLogic

class ModelTrainer:
    def __init__(self):
        
        # Khởi tạo simulator
        self.sim = SAGSINsSim()

        # Routing logic + cache
        self.logic = RoutingLogic(self.sim)
        self.model_cache = {}
        self.cache_file = 'pso_models_cache.pkl'
        self.load_cache()

    def load_cache(self):
        if os.path.exists(self.cache_file):
            with open(self.cache_file, 'rb') as f:
                self.model_cache = pickle.load(f)
                print(f"Loaded {len(self.model_cache)} models from cache")
    
    def save_cache(self):
        """Save trained models to cache file"""
        try:
            with open(self.cache_file, 'wb') as f:
                pickle.dump(self.model_cache, f)
            print(f"Saved {len(self.model_cache)} models to cache")
        except Exception as e:
            print(f"Error saving cache: {e}")
    
    def get_route_signature(self, start_idx, end_idx):
        """Create a signature for route type based on layer combinations"""
        start_layer = self.sim.node_layer_indices[start_idx]
        end_layer = self.sim.node_layer_indices[end_idx]
        return f"layer_{start_layer}_to_{end_layer}"
    
    def train_for_route_type(self, start_idx, end_idx, epochs=100, particles=50):
        signature = self.get_route_signature(start_idx, end_idx)
        if signature in self.model_cache:
            print(f"Model for {signature} already exists, using cached version")
            return self.model_cache[signature]['weights']

        print(f"Training new model for route type: {signature}")
        edges, adjustable_edges = self.logic.prepare_edges()

        # truyền epochs/particles nếu train_policy hỗ trợ
        best_weights = self.logic.train_policy(edges=edges, start_idx=start_idx, end_idx=end_idx,
                                            epochs=epochs, num_particles=particles,
                                            adjustable_edges=adjustable_edges)

        self.model_cache[signature] = {
            'weights': best_weights,
            'trained_at': datetime.now().isoformat(),
            'start_layer': self.sim.node_layer_indices[start_idx],
            'end_layer': self.sim.node_layer_indices[end_idx],
            'epochs': epochs,
            'particles': particles
        }
        if np.isclose(np.mean(best_weights), 0.0):
            print(f"[WARNING] Model for {signature} may be invalid (weights near zero)")
        return best_weights

    
    def train_all_layer_combinations(self, epochs=100, particles=50):
        """Pre-train models for all possible node pairs across layer combinations"""
        layer_nodes = {0: [], 1: [], 2: [], 3: []}
        for idx, layer in enumerate(self.sim.node_layer_indices):
            layer_nodes[layer].append(idx)

        total_trained = 0
        for start_layer in range(4):
            for end_layer in range(4):
                if layer_nodes[start_layer] and layer_nodes[end_layer]:
                    for start_idx in layer_nodes[start_layer]:
                        for end_idx in layer_nodes[end_layer]:
                            if start_idx == end_idx:
                                continue  # bỏ qua nếu trùng node

                            signature = f"{start_idx}_to_{end_idx}"
                            if signature not in self.model_cache:
                                print(f"Training model for {signature}")
                                self.train_for_route_type(start_idx, end_idx, epochs, particles)
                                total_trained += 1
                            else:
                                print(f"Model for {signature} already exists")

        self.save_cache()
        print(f"✅ Training completed for {total_trained} node pairs across all layer combinations")

    
    def get_best_weights(self, start_idx, end_idx):
        """Get best weights for a route, using cached model if available"""
        signature = self.get_route_signature(start_idx, end_idx)
        
        if signature in self.model_cache:
            return self.model_cache[signature]['weights']
        else:
            # Fallback to quick training if no cached model
            print(f"No cached model for {signature}, training quickly...")
            return self.train_for_route_type(start_idx, end_idx, epochs=10, particles=5)
    
    def clear_cache(self):
        """Clear all cached models"""
        self.model_cache = {}
        if os.path.exists(self.cache_file):
            os.remove(self.cache_file)
        print("Cache cleared")
    
    def get_cache_info(self):
        """Get information about cached models"""
        info = {}
        for signature, data in self.model_cache.items():
            info[signature] = {
                'trained_at': data['trained_at'],
                'start_layer': data['start_layer'],
                'end_layer': data['end_layer']
            }
        return info

def train_models():
    """Standalone function to pre-train all models"""
    # No need to load config for points_per_layer since it's read from CSV
    trainer = ModelTrainer()
    trainer.train_all_layer_combinations(epochs=100, particles=50)
    print("Pre-training completed!")

if __name__ == "__main__":
    train_models()
