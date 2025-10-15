import threading
from app_vpython import VPythonApp

if __name__ == "__main__":
    app = VPythonApp()
    try:
        app.run()
    except KeyboardInterrupt:
        app.stop()
