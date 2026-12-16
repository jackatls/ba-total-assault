"""Recheck the R85 EX corpus with the persistent entity helper."""
from replay_timer_routes_r87 import main

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main(88)
