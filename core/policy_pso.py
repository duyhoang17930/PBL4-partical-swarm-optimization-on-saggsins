import numpy as np

class PolicyPSO:
    """PSO để tối ưu policy routing"""
    def __init__(self, num_particles=20, dim=None, w=0.7, c1=1.5, c2=1.5):
        self.num_particles = num_particles
        self.dim = dim
        self.w, self.c1, self.c2 = w, c1, c2
        self.positions = None
        self.velocities = None
        self.best_pos = None
        self.best_scores = None
        self.global_best = None
        self.global_score = np.inf
        
    def initialize(self, dim):
        """Khởi tạo particles với dimension cho trước"""
        self.dim = dim
        self.positions = np.random.randn(self.num_particles, dim) * 0.5
        self.velocities = np.zeros((self.num_particles, dim))
        self.best_pos = self.positions.copy()
        self.best_scores = np.full(self.num_particles, np.inf)
        self.global_best = None
        self.global_score = np.inf
    
    def optimize(self, fitness_func, iterations=50):
        """Chạy PSO optimization"""
        for it in range(iterations):
            for i in range(self.num_particles):
                score = fitness_func(self.positions[i])
                
                if score < self.best_scores[i]:
                    self.best_scores[i] = score
                    self.best_pos[i] = self.positions[i].copy()
                    
                if score < self.global_score:
                    self.global_score = score
                    self.global_best = self.positions[i].copy()
            
            # Update velocity + position
            if self.global_best is not None:
                r1, r2 = np.random.rand(), np.random.rand()
                self.velocities = (self.w * self.velocities +
                                 self.c1 * r1 * (self.best_pos - self.positions) +
                                 self.c2 * r2 * (self.global_best - self.positions))
                self.positions += self.velocities
            
            if it % 20 == 0:
                print(f"PSO Iter {it}: best score = {self.global_score:.4f}")
                
        return self.global_best
