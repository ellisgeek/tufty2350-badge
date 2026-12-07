"""The badge's looks, in the order holding UP + DOWN steps through them. The
first is the default on a fresh badge."""

from looks.cracktro import Cracktro
from looks.nfo import Nfo
from looks.outrun import Outrun
from looks.stock import Stock
from looks.tunnel import Tunnel

LOOKS = (Tunnel, Stock, Cracktro, Nfo, Outrun)
