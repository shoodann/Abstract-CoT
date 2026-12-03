"""Run saved-checkpoint inference on custom questions or a small frozen test subset; training is never started by this entrypoint."""

from abstract_cot_pilot.inference import main

if __name__ == '__main__':
    main()
