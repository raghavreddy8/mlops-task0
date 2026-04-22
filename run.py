import argparse
import json
import logging
import sys
import time
import os

import numpy as np
import pandas as pd
import yaml
import csv


def setup_logging(log_file):
    logging.basicConfig(
        filename=log_file,
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )


def load_config(config_path):
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)
    # Validate required fields exist
    for key in ["seed", "window", "version"]:
        if key not in config:
            raise ValueError(f"Missing config key: {key}")
    return config


def load_data(input_path):
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")

    # Strip outer quotes from each line (Excel wraps entire rows in quotes)
    try:
        with open(input_path, 'r', encoding='utf-8-sig') as f:
            lines = f.read().strip().split('\n')
        
        # Remove surrounding quotes from each line if present
        cleaned_lines = '\n'.join(
            line.strip().strip('"') for line in lines if line.strip()
        )
        
        import io
        df = pd.read_csv(io.StringIO(cleaned_lines))

    except Exception as e:
        raise ValueError(f"Invalid CSV format: {e}")

    if df.empty:
        raise ValueError("Input CSV is empty")
    if 'close' not in df.columns:
        raise ValueError(f"Missing required column: close. Columns found: {list(df.columns)}")

    return df


def write_metrics(output_path, data):
    with open(output_path, "w") as f:
        json.dump(data, f, indent=2)
    print(json.dumps(data, indent=2))  # Also print to stdout (Docker requirement)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--log-file", required=True)
    args = parser.parse_args()

    setup_logging(args.log_file)
    start_time = time.time()
    version = "v1"  # fallback before config loads

    try:
        logging.info("Job started")

        # 1. Load config
        config = load_config(args.config)
        seed = config["seed"]
        window = config["window"]
        version = config["version"]
        np.random.seed(seed)
        logging.info(f"Config loaded: seed={seed}, window={window}, version={version}")

        # 2. Load data
        df = load_data(args.input)
        logging.info(f"Rows loaded: {len(df)}")

        # 3. Rolling mean
        df["rolling_mean"] = df["close"].rolling(window=window).mean()
        logging.info("Rolling mean computed")

        # 4. Signal (only where rolling_mean is valid)
        valid = df["rolling_mean"].notna()
        df["signal"] = 0
        df.loc[valid, "signal"] = (df.loc[valid, "close"] > df.loc[valid, "rolling_mean"]).astype(int)
        logging.info("Signal generated")

        # 5. Metrics
        rows_processed = len(df)
        signal_rate = round(df.loc[valid, "signal"].mean(), 4)
        latency_ms = int((time.time() - start_time) * 1000)

        metrics = {
            "version": version,
            "rows_processed": rows_processed,
            "metric": "signal_rate",
            "value": signal_rate,
            "latency_ms": latency_ms,
            "seed": seed,
            "status": "success"
        }
        logging.info(f"Metrics: {metrics}")
        write_metrics(args.output, metrics)
        logging.info("Job completed successfully")
        sys.exit(0)

    except Exception as e:
        logging.error(f"Job failed: {e}")
        error_metrics = {"version": version, "status": "error", "error_message": str(e)}
        write_metrics(args.output, error_metrics)
        sys.exit(1)


if __name__ == "__main__":
    main()
