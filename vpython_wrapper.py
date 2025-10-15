class VPythonSafeWrapper:
    """Safe wrapper for VPython operations to handle missing methods"""
    
    def __init__(self, original_app):
        self.original_app = original_app
        
    def __getattr__(self, name):
        """Safely delegate attribute access"""
        if hasattr(self.original_app, name):
            return getattr(self.original_app, name)
        else:
            # Return a no-op function for missing methods
            def no_op(*args, **kwargs):
                print(f"Warning: Method {name} not available in VPython app")
                return None
            return no_op
    
    def safe_check_learning_server(self):
        """Safe implementation of _check_learning_server"""
        if hasattr(self.original_app, '_check_learning_server'):
            return self.original_app._check_learning_server()
        return True  # Default to True if method doesn't exist
