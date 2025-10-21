import sys
import traceback
import os
from train_model.model_trainer import train_models

def main():
    print("Starting PSO model pre-training...")
    print("This may take several minutes...")
    
    try:
        train_models()
        print("\n✅ Pre-training completed successfully!")
        print("📁 Models saved to: pso_models_cache.pkl")
        print("🚀 You can now start the server with pre-trained models")
    except Exception as e:
        print("\n❌ Error during training!")
        traceback.print_exc()  # In toàn bộ stack trace
        sys.exit(1)

if __name__ == "__main__":
    main()
