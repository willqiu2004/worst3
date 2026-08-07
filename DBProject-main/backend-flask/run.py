import os
import sys


LOCAL_PACKAGES = os.path.join(os.path.dirname(__file__), ".packages")
if os.path.isdir(LOCAL_PACKAGES):
    sys.path.insert(0, LOCAL_PACKAGES)

from app import create_app
from app.config import Config


app = create_app()


if __name__ == "__main__":
    app.run(host=Config.HOST,       # 默认 177.0.0.1
            port=Config.PORT,       # 默认 8081
            debug=Config.DEBUG)

