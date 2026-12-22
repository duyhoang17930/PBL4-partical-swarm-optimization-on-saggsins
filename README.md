<p align="center">
  <img src=".github/assets/banner.svg" alt="SAGSINS Routing: particle swarms find routes across space, air and ground" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/PyTorch-EE4C2C?style=flat-square&logo=pytorch&logoColor=white" alt="PyTorch">
  <img src="https://img.shields.io/badge/Flask-SocketIO-000000?style=flat-square&logo=flask&logoColor=white" alt="Flask SocketIO">
  <img src="https://img.shields.io/badge/Course-PBL4-CA8A04?style=flat-square" alt="Course PBL4">
</p>

<p align="center">
  <img src="https://skillicons.dev/icons?i=py,pytorch,flask" alt="Built with py, pytorch, flask">
</p>

A comprehensive Python-based system for intelligent route optimization and network simulation using advanced machine learning techniques, including Particle Swarm Optimization (PSO) and Deep Neural Networks.

## 📋 Table of Contents

- [Overview](#-overview)
- [Features](#-features)
- [Project Structure](#-project-structure)
- [Requirements](#-requirements)
- [Installation](#-installation)
- [Usage](#-usage)
- [Architecture](#%EF%B8%8F-architecture)
- [Configuration](#%EF%B8%8F-configuration)
- [License](#-license)

## 🎯 Overview

SAGSINS is an intelligent routing optimization system that combines:
- **Particle Swarm Optimization (PSO)** for policy optimization
- **Deep Learning** using PyTorch for model training and prediction
- **Real-time 3D Visualization** using VPython
- **WebSocket-based Communication** for client-server interaction
- **Reinforcement Learning** environment with OpenAI Gym

The system is designed to efficiently find optimal routes in complex network topologies while adapting dynamically to changing conditions.

## ✨ Features

- **Intelligent Route Optimization**: PSO-based algorithm for finding near-optimal routing paths
- **Machine Learning Integration**: PyTorch-based neural network models for predictive optimization
- **Real-time Visualization**: 3D visualization of routes and network topology using VPython
- **Server-Client Architecture**: Flask-based API with WebSocket support for real-time communication
- **Data Generation**: Automated route and node data generation for testing
- **Model Training**: Comprehensive training pipeline with model caching and optimization
- **Performance Metrics**: Built-in visualization and analysis tools for route performance

## 📁 Project Structure

```
PBL4/
├── core/                        # Core application logic
│   ├── app_logic.py            # Main routing logic and algorithm implementation
│   ├── policy_pso.py           # PSO policy optimization
│   ├── node.py                 # Node representation and management
│   ├── functions.py            # Utility functions
│   └── __pycache__/
├── server/                      # Backend server
│   ├── server.py               # Flask application and API endpoints
│   ├── sagsins.py              # SAGSINS simulation engine
│   └── __pycache__/
├── visualization/              # Frontend visualization
│   ├── main_vpython.py         # VPython application entry point
│   ├── app_vpython.py          # VPython visualization implementation
│   ├── static.py               # Static visualization utilities
│   └── __pycache__/
├── train_model/                # Model training module
│   ├── model_trainer.py        # Training pipeline and model management
│   ├── train_script.py         # Training script entry point
│   └── __pycache__/
├── data/                        # Data management
│   ├── generate_data.py        # Data generation utilities
│   ├── nodes_data.csv          # Node configuration data
│   ├── generated_routes_extended.csv  # Generated route data
│   └── __pycache__/
├── plots/                       # Visualization outputs
├── assets/                      # Static assets and resources
├── requirements.txt            # Python dependencies
├── a.env                        # Environment configuration
├── huong_dan_cai_dat.txt       # Vietnamese setup guide
└── README.md                    # This file
```

## 📦 Requirements

- Python 3.8 or higher
- pip package manager
- Virtual environment (recommended)

### Core Dependencies

- **PyTorch** (≥1.9.0) - Deep learning framework
- **Flask** (≥2.0.0) - Web framework
- **Flask-SocketIO** (≥5.0.0) - Real-time communication
- **VPython** (≥7.6.0) - 3D visualization
- **OpenAI Gym** (0.21.0) - Reinforcement learning environment
- **NumPy** (≥1.21.0) - Numerical computing
- **Pandas** (≥1.3.0) - Data manipulation
- **Matplotlib** (≥3.4.0) - Plotting and visualization

See `requirements.txt` for complete dependency list.

## 🚀 Installation

### 1. Clone or Download the Project

```bash
git clone https://github.com/duyhoang17930/PBL4-partical-swarm-optimization-on-saggsins
cd PBL4-partical-swarm-optimization-on-saggsins
```

### 2. Create Virtual Environment (Recommended)

**Windows:**
```bash
python -m venv env
env\Scripts\activate
```

**Linux/Mac:**
```bash
python3 -m venv env
source env/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment

Create or update `a.env` with your configuration settings if needed.

## 💻 Usage

### Start the Server

Open a terminal and run:

```bash
python -m server.server
```

The Flask server will start and listen for WebSocket connections. The server will:
- Load pre-trained models
- Initialize the simulation engine
- Start the WebSocket server for real-time communication

**Default Server URL:** `http://localhost:5000`

### Launch the Visualization Client

Open another terminal and run:

```bash
python -m visualization.main_vpython
```

This will:
- Connect to the server via WebSocket
- Display 3D visualization of the network topology
- Show route optimization in real-time
- Allow interactive control of the simulation

### Train the Model

To train or retrain the machine learning models:

```bash
python -m train_model.train_script
```

### Generate Test Data

To generate new test data:

```bash
python -m data.generate_data
```

## 🏗️ Architecture

### System Components

1. **Simulation Engine (SAGSINS)**
   - Graph construction from node data
   - Route generation and validation
   - Distance calculation and normalization
   - Environment for reinforcement learning

2. **Routing Logic**
   - PSO-based policy optimization
   - Adjacency matrix construction
   - Edge preparation and validation
   - Routing decision making

3. **Policy Optimization (PSO)**
   - Particle Swarm Optimization implementation
   - Policy evaluation and improvement
   - Adaptive parameter adjustment

4. **Machine Learning**
   - Neural network model training
   - Model caching and versioning
   - Batch processing for predictions
   - Loss calculation and optimization

5. **Server API**
   - RESTful endpoints for configuration
   - WebSocket for real-time updates
   - Session management
   - Event broadcasting

6. **Visualization**
   - 3D scene rendering with VPython
   - Real-time object updates
   - Interactive controls
   - Performance metrics display

## ⚙️ Configuration

### Environment Variables

Configure settings in `a.env`:

```env
# Server configuration
FLASK_HOST=localhost
FLASK_PORT=5000
DEBUG=False

# Model configuration
MODEL_PATH=./models/
USE_CACHE=True

# Simulation parameters
MAX_NODES=50
MAX_DISTANCE=5.0
```

### Model Parameters

Edit `core/policy_pso.py` to adjust:
- PSO parameters (inertia, cognitive/social coefficients)
- Particle swarm size
- Iteration limits

### Visualization Settings

Modify `visualization/app_vpython.py` to customize:
- Scene resolution
- Camera angles
- Rendering speed
- Object colors and styles

## 📊 Data Formats

### Node Data (`nodes_data.csv`)

```csv
node_id,x,y,z,label
0,10.5,20.3,5.0,Node_0
1,15.2,25.1,5.0,Node_1
...
```

### Routes Data (`generated_routes_extended.csv`)

```csv
route_id,nodes,distance,success_count,total_routes
0,"[0,5,10,3]",45.32,45,50
...
```

## 🔧 Troubleshooting

### Port Already in Use
If port 5000 is occupied, modify the port in `server.py`:
```python
socketio.run(app, host='localhost', port=5001)
```

### Module Import Errors
Ensure all packages are installed:
```bash
pip install -r requirements.txt --upgrade
```

### VPython Display Issues
- Update graphics drivers
- Ensure NVIDIA/AMD drivers are up-to-date
- Use compatible Python version (3.8-3.10 recommended)

### Server Connection Failed
- Verify server is running first
- Check firewall settings
- Ensure correct host and port in client configuration

## 📝 License

This project is created for educational and research purposes.

## 📧 Support

For issues, questions, or contributions, please refer to the project documentation or contact the development team.

---

**Last Updated:** February 2026
**Python Version:** 3.8+
**Status:** Active Development
