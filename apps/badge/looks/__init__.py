"""The badge's looks, in the order holding UP / DOWN steps through them. The
first is the default on a fresh badge."""

from looks.caustics import Caustics
from looks.cracktro import Cracktro
from looks.fire import Fire
from looks.metaballs import Metaballs
from looks.nfo import Nfo
from looks.outrun import Outrun
from looks.plasma import Plasma
from looks.stock import Stock
from looks.tunnel import Tunnel
from looks.voxel import Voxel

LOOKS = (Tunnel, Stock, Cracktro, Nfo, Outrun, Metaballs, Plasma, Fire, Caustics, Voxel)
