"""Run vLLM inference by default, or select the HF reference path explicitly with --backend hf."""

import argparse
import sys

if __name__ == '__main__':
    selector = argparse.ArgumentParser(add_help=False)
    selector.add_argument('--backend', choices=['vllm', 'hf'], default='vllm')
    selected, remaining = selector.parse_known_args()
    if selected.backend == 'vllm':
        from abstract_cot_pilot.vllm_backend import main
        sys.argv = [sys.argv[0], 'infer']+remaining
    else:
        from abstract_cot_pilot.inference import main
        sys.argv = [sys.argv[0]]+remaining
    main()
