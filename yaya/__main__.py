"""命令行入口：python -m app [--port 8765]。"""
import argparse

import uvicorn


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="鸭鸭 V1.0")
    parser.add_argument("--port", default=8765, type=int)
    args = parser.parse_args()
    uvicorn.run("yaya.main:app", host="127.0.0.1", port=args.port, reload=False)
