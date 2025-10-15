from dataclasses import dataclass


@dataclass
class Node:
    theta: float
    phi: float
    dtheta_dt: float
    color: str
    name: str = ""