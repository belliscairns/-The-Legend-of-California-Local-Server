"""Server-owned harvestable trees, loose timber and sled cargo for local play."""
import logging
import math
from dataclasses import dataclass
from .. import switches
from . import big_sled, foliage, hud_status, log_holder, log_moves, loot, producer, prompts, spawns, terrain, tree_smooth

log = logging.getLogger("ds.timber")
TREE, LOG = 13031, 13032
ASSETS = {
    TREE: "/Game/Alta/Environments/Biomes/OakWoodlands/cottonwood_01/cottonwood_lrg_02",
    LOG: "/Game/Alta/Environments/Props/Generic/Wood/Log/SM_Log_Bark_Med_A",
}


def announce():
    for n, path in ASSETS.items():
        asset = producer.ds_asset_id(path + "." + path.rsplit("/", 1)[1])
        if producer.ANNOUNCED.setdefault(n, asset) != asset:
            raise ValueError("timber asset id in use")


def show(world, mesh, pos, yaw=0., scale=None):
    spawn = loot._spawn(loot.BAG_CARRIER, loot.placed(mesh), pos, yaw)
    spawn.scale = scale
    return world.add_thing(spawn).number


def move(world, number, pos, yaw, pitch=0., roll=0.):
    entity = world.things[number].entity
    spawns.put(entity, pos, None, max(1, world.producer.frame_index + 1) + getattr(world, "frames_ahead", 0))
    entity.rotation = (pitch, yaw, roll)


# ALTA_TREES=steady,fall,reach (each word by itself, nothing without it; 25 December 2026, the owner's playtest). NOT SEEN in the game yet.
#   steady  no server tree where the game's own trees are known; elsewhere fewer, and they come and go far away, not at 35 m
#   fall    one of the game's own trees that is felled falls: a stand-in takes its place (ALTA_PLANT_GONE=tree hides the real one),
#           then logs and a stump, as with a server tree. Every kind falls as a cottonwood: the only tree whose file name is known
#   reach   the axe reaches a tree a step farther off, and a felled trunk along its whole length, not only at its foot
WORDS = ("steady", "fall", "reach")
SHOW, HIDE, MOST = 11000., 13500., 14                    # OURS: "steady"
STEP_BACK, BESIDE, LYING = 70., 35., 1000.               # OURS: "reach": farther than the blow, wider than the trunk, along a felled one
FALL, LIES = 1.8, 1.6                                    # OURS: seconds of the fall; how long a thin tree lies before it is gone
# OURS (28 December 2026, the owner's note 68): what "fall" says when nothing falls, because the game's own tree is in no grid that was read
# (plant_gone.py) and stays drawn. "Timber! Chop the fallen trunk" was said of a pine that stood there as before; the logs came all the same
STANDS = "The tree is cut but does not fall here: chop it again"


def words() -> frozenset:
    return frozenset(w.strip() for w in switches.text("ALTA_TREES").lower().split(",")) & frozenset(WORDS)


SLED = "log_sled"
CAPACITY = 8
F, SHIFT = 25, 18


def offset(p, yaw, along, side=0, up=0):
    a = math.radians(yaw)
    c, s = math.cos(a), math.sin(a)
    return p[0]+along*c-side*s, p[1]+along*s+side*c, p[2]+up


def distance(a, b):
    return math.hypot(a[0]-b[0], a[1]-b[1])


@dataclass(eq=False)
class Piece:
    pos: tuple
    yaw: float
    step: list
    number: int | None = None
    sled: int | None = None


class Timber:
    """The world owns the material. Only nearby pieces have a network entity.
    Transient things belong to the join. Only their coordinates, cut state and load are saved.
    """
    def __init__(self, server):
        self.server, self.w, self.g = server, server.world, server.gather
        self.p = server.trade.placing
        self.p.timber = self.g.timber = self
        self.trees, self.logs, self.falls = {}, [], {}
        self.hand = self.tow = None
        self.hitched = None                              # big_sled.py: (the sled, the horse's id)
        self.target = None
        self.held = True
        self.slot = None
        self.next_scan = 0.
        self.last_hint = ""
        self.hints = set()
        self.yaw = 0.
        self.pending = {}
        self.on = words()
        self.carry_words = log_holder.words()            # ALTA_LOG_CARRY
        self.stand_ins = set()                           # keys in self.trees that stand for one of the game's own trees
        self.thin = {}                                   # a felled thin one -> when it is taken away
        self.notches = {}                                # tree_notch.py: key -> (the game's tree, the thing that stands for it)
        announce()
        from . import tree_notch
        tree_notch.begin()
        self.w.at(self.w.clock + .1, self.tick)

    def note(self, msg):
        log.info("[TIMBER] %s", msg)
        hud = hud_status._now
        if hud is None:
            self.g.say(msg)
            return
        # A prompt for an interaction that just ended must not play six seconds later.
        hud.queue[:] = [n for n in hud.queue if n not in self.hints]
        if hud.active in self.hints:
            hud.over()
        if not hud.say(msg):
            self.g.say(msg)
        else:
            self.hints.add(hud_status.number_for(msg))

    def ground(self, p, lift=0):
        z = self.g.land.at(*p[:2]) if self.g.land else None
        return p[0], p[1], (p[2] if z is None else z) + lift

    def near(self, pos, radius, view=True):
        here = self.g.feet()
        if abs(here[2]-pos[2]) > 230 or distance(here, pos) > radius:
            return False
        if not view or distance(here, pos) < 70:
            return True
        angle = math.degrees(math.atan2(pos[1]-here[1], pos[0]-here[0]))
        return abs((angle-self.yaw+180)%360-180) < 65

    def sites(self):
        # Sparse server trees in clear patches. Do not draw another upright tree on top of a native instance.
        x,y,z = self.g.feet()
        places = self.g._places()
        steady = "steady" in self.on
        far, across, apart = (HIDE, 5, 3) if steady else (3400, 1, 1)
        for i in range(round(x/3000)-across,round(x/3000)+across+1):
            for j in range(round(y/3000)-across,round(y/3000)+across+1):
                if i % apart or j % apart:
                    continue
                p = (3000*i + (i*657+j*319)%1200, 3000*j + (i*743+j*971)%1200, z)
                if distance(p, (x,y)) > far:
                    continue
                if steady and (places and places.known(*p[:2]) or not self.g.land or self.g.land.at(*p[:2]) is None):
                    continue                             # the game's own trees stand there; or nobody knows how high the ground is
                p = self.ground(p)
                if p[2] < 65 or not steady and abs(z-p[2]) > 1400 or (self.g.land and (self.g.land.slope(*p[:2]) or 0) > 25):
                    continue
                if places and (places.around(*p[:2], 440, "tree") or places.around(*p[:2], 350, "rock")):
                    continue
                yield p

    def add_tree(self, pos):
        tree = foliage.Thing("LocalCottonwood", {"kind":"tree", "recipe":"Wood_Cottonwood", "extent":(200,200,1456)}, (*pos,.76))
        key = ("tree", tree.id, 0)
        site = self.g.sites.get(key)
        if key in self.trees or (site and site.back is not None):
            return
        stump = site and site.steps and site.steps[0][0] == "stump"
        n = self.spawn(LOG if stump else TREE, pos, scale=(2.,2.,.18) if stump else (.76,)*3)
        if n is not None:
            self.trees[key] = (tree,n)
            if site and site.steps and site.steps[0][0] == "trunk":
                self.falls[key] = (self.w.clock-3, self.pending.get(tree.id,0.))
            log.info("[TIMBER] tree %s at %s",n,pos)

    def native(self, key, site):
        """The game's own tree of this site as foliage.py has it, or None."""
        places = self.g._places()
        if places is None or site.at is None:
            return None
        return next((t for t in places.around(*site.at[:2], 50, "tree") if t.id == key[1]), None)

    @staticmethod
    def _can_go(site) -> bool:
        """Is the game's own tree in a grid that was read, so that it can be told to hide it?"""
        from . import plant_gone
        grids = plant_gone.load() if "tree" in plant_gone.words() else None
        return grids is not None and bool(grids.find(site.at))

    def stand_in(self, key, site, began):
        """What is left of one of the game's own trees comes into the world: the falling or fallen trunk, or the stump."""
        from . import plant_gone
        if "fall" not in self.on or "tree" not in plant_gone.words() or key in self.trees:
            return
        tree, grids = self.native(key, site), plant_gone.load()
        if tree is None or grids is None or not grids.find(site.at):
            return                                       # the game would go on drawing the real one beside it
        pos, stump = (tree.x, tree.y, tree.z), bool(site.steps) and site.steps[0][0] == "stump"
        wide = min(4., max(.4, 2. * tree.thick / 55.))
        from . import tree_kinds                         # ALTA_TREE_KIND: its own kind, not a cottonwood
        mesh, scale = (LOG, (wide, wide, .18)) if stump else tree_kinds.looks(tree) or (TREE, (tree.height / 2912.,)*3)
        n = self.spawn(mesh, pos, scale=scale)
        if n is None:
            return
        self.trees[key] = tree, n
        self.stand_ins.add(key)
        if not stump:
            self.falls[key] = began, self.pending.get(key[1], 0.)
        log.info("[TIMBER] %s %s stands for %s", "stump" if stump else "falling tree", n, key[1])

    def drop(self, key):
        """The thing of this tree leaves the world."""
        tree = self.trees.pop(key, None)
        self.falls.pop(key, None)
        self.thin.pop(key, None)
        self.stand_ins.discard(key)
        if tree is not None:
            self.w.remove_thing(tree[1])

    def lying(self, key, eye, end):
        """Does the swing meet this felled trunk anywhere along it?"""
        if "reach" not in self.on or key not in self.falls:
            return False
        tree, yaw = self.trees[key][0], self.falls[key][1]
        for i in range(0, int(min(LYING, tree.height * .7)), 40):
            x, y, z = offset((tree.x, tree.y, tree.z), yaw, i)
            low = self.ground((x, y, z))[2]
            z = low if abs(low - z) < 150 else z
            for t in range(0, 11):
                p = [a + (b - a) * t / 10 for a, b in zip(eye, end)]
                if math.hypot(p[0]-x, p[1]-y) <= tree.radius + BESIDE and z - 60 <= p[2] <= z + tree.thick + 60:
                    return True
        return False

    def spawn(self, mesh, pos, yaw=0., scale=None):
        try:
            number = show(self.w, mesh, pos, yaw, scale)
            self.w.things[number].join = True
            return number
        except ValueError as exc:
            if "no room" not in str(exc):
                raise
            return None  # retry on the next interest pass

    def scan(self):
        here = self.g.feet()
        steady = "steady" in self.on
        show, hide, most = (SHOW, HIDE, MOST) if steady else (3400., 4100., 3)
        for k in [k for k in self.stand_ins if k not in self.g.sites or k in self.trees and self.g.sites[k].back is not None and k not in self.thin]:
            self.drop(k)                                 # it has grown back, or nothing is left of it
        for k,(tree,n) in list(self.trees.items()):
            if tree.far(*here[:2]) > hide and not getattr(tree, "stays", False) or n not in self.w.things:    # stays: ancient_trees.py
                self.w.remove_thing(n)
                self.trees.pop(k)
                self.falls.pop(k,None)
                self.stand_ins.discard(k)
        if "fall" in self.on:
            for k,site in self.g.sites.items():
                if (k[0] == "tree" and k not in self.trees and site.back is None and site.at is not None and site.steps
                        and site.of > len(site.steps) and site.steps[0][0] in ("trunk","stump") and distance(here,site.at) < show):
                    self.stand_in(k,site,self.w.clock-3)
        from . import tree_kinds, tree_notch
        tree_notch.scan(self)                            # ALTA_TREE_NOTCH
        tree_kinds.tidy(self)
        log_holder.lost(self)
        for piece in self.logs:
            if piece is not self.hand and piece.sled is None and distance(here,piece.pos)>3200:
                self.hide(piece)
        for piece in sorted(self.logs,key=lambda r:distance(here,r.pos)):
            if piece.number is None and distance(here,piece.pos)<2700:
                self.render(piece)
        for pos in sorted(self.sites(),key=lambda p:distance(here,p)):
            if len(self.trees)-len(self.stand_ins)>=most:
                break
            if steady and distance(here,pos)>show:
                break                                    # nearest first: the others are farther still
            if not any(distance(pos,self.w.things[n].place)<230 for n in self.p.up if n in self.w.things):
                self.add_tree(pos)

    def tick(self):
        if getattr(self.server,"timber",None) is not self:
            return
        self.w.at(self.w.clock+tree_smooth.wait(.033),self.tick)      # ALTA_TREE_SMOOTH: every step
        if self.w.player is None:
            return
        if self.w.clock >= self.next_scan:
            self.next_scan = self.w.clock+.6
            self.scan()
        for k in [k for k,when in self.thin.items() if self.w.clock >= when]:
            self.drop(k)
        for k,(start,yaw) in self.falls.items():
            tree,n = self.trees[k]
            t = min(1., max(0., tree_smooth.since(self,k,start)/tree_smooth.seconds(tree,FALL)))
            if t < 1 or self.w.things[n].entity.rotation != (-88.,yaw,0.):
                move(self.w,n,(tree.x,tree.y,tree.z),yaw,tree_smooth.angle(t,-88.))
        if self.tow is not None:
            self.pull()
        big_sled.step(self)
        if self.hand:
            self.render(self.hand)
        log_moves.step(self)

    def hit(self, how, tool):
        if not how.startswith("axe"):
            return False
        piece = self.nearest_log(260)
        if piece:
            piece.step[1] -= tool["damage"]
            from . import chips, sound                       # ALTA_SOUNDS, ALTA_CHIPS
            sound.worked(self.w, "tree", "log", "log", piece.step[1] <= 0)
            chips.hit(self.g, how, "tree", "log", piece.pos, 20.)
            if piece.step[1] <= 0:
                self.logs.remove(piece)
                self.hide(piece)
                log_moves.chopped(self,piece)                # ALTA_LOG_SPLIT
                self.g.deliver_step(piece.step, tool, how, "tree")
                self.note("Log split into wood")
            return True
        here, ahead = self.g._aim()
        more, slack = (STEP_BACK, BESIDE) if "reach" in self.on else (0., foliage.SLACK)
        end = tuple(v + (self.g._reach(how)+more)*a for v,a in zip(here,ahead))
        for key,(tree,n) in sorted(self.trees.items(),key=lambda item:item[1][0].far(*here[:2])):
            gap,_ = foliage._to_upright(here,end,tree)
            if gap > tree.radius + slack and not self.lying(key,here,end):
                continue
            if key in self.falls and self.w.clock-self.falls[key][0] < tree_smooth.seconds(tree,FALL) or key in self.thin:
                return True
            self.g.work_thing(tree,how,tool,"tree")
            return True
        return False

    def cut(self, key, site, stage):
        self._cut(key, site, stage)
        if stage == "tree" and key in self.falls:
            from . import chips                              # ALTA_CHIPS=leaves: where the crown lands
            tree, yaw = self.trees[key][0], self.falls[key][1]
            chips.fell(self.w, f"{tree.key} {site.name}", self.ground(offset((tree.x,tree.y,tree.z),yaw,tree.height*.6),60), tree_smooth.seconds(tree,FALL))

    def _cut(self, key, site, stage):
        if stage == "tree" and key in self.trees:
            yaw = self.yaw + 34
            self.falls[key] = self.w.clock, yaw
            self.pending[key[1]] = yaw
            self.note("Timber! Chop the fallen trunk" if "reach" in self.on else "Timber! Chop the fallen trunk at its base")
        elif stage == "tree" and "fall" in self.on:      # one of the game's own
            self.pending[key[1]] = self.yaw + 34
            self.stand_in(key,site,self.w.clock)
            if not site.steps:                           # a thin one: the wood is won at once, the tree lies there for a moment
                self.pending.pop(key[1])
                if key in self.trees:
                    self.thin[key] = self.w.clock + tree_smooth.seconds(self.trees[key][0],FALL) + LIES
            else:
                self.note("Timber! Chop the fallen trunk" if key in self.trees or self._can_go(site) else STANDS)
        if stage == "tree" and key in self.trees:
            from . import knockdown                      # ALTA_KNOCKDOWN=tree: who stands where it comes down
            knockdown.tree_down(self,self.trees[key][0],self.yaw + 34,tree_smooth.seconds(self.trees[key][0],FALL))
        elif stage == "trunk" and site.at:
            yaw = self.pending.pop(key[1],self.yaw + 34)
            self.falls.pop(key,None)
            if key in self.trees:
                self.w.remove_thing(self.trees.pop(key)[1])
                self.stand_ins.discard(key)
            pieces = [s for s in site.steps if s[0]=="log"]
            site.steps[:] = [s for s in site.steps if s[0]!="log"]
            for i,step in enumerate(pieces):
                pos = self.ground(offset(site.at,yaw,98+160*(i//3),(i%3-1)*39),16)
                self.logs.append(Piece(pos,yaw,step))
            self.next_scan = 0
            from . import named_wood                         # ALTA_NAMED_WOOD: "Oak logs"
            self.note(f"{named_wood.words(pieces)}  |  F carry  |  Axe to split")
        elif stage == "stump" and key in self.trees:
            self.w.remove_thing(self.trees.pop(key)[1])
            self.stand_ins.discard(key)

    def hide(self,piece):
        if piece.number is not None:
            self.w.remove_thing(piece.number)
            piece.number = None

    def render(self,piece):
        # The log mesh stands on its end and extends along local Z.
        mid,yaw = piece.pos,piece.yaw
        if piece is self.hand:
            mid,yaw = offset(self.g.feet(),self.yaw,86,12,125),self.yaw+90
        elif piece.sled is not None:
            sled = self.w.things.get(piece.sled)
            if sled is None:
                piece.sled = None
            else:
                i = self.load_of(piece.sled).index(piece)
                big = big_sled.is_it(self.p.up.get(piece.sled))
                if big and i >= big_sled.DRAWN:
                    self.hide(piece)
                    piece.pos = tuple(sled.place)
                    return
                yaw = (sled.entity.rotation or (0,0,0))[1]
                along,side,up = big_sled.at(i) if big else (0,*log_holder.spot(i)) if log_holder.is_holder(self,piece.sled) else (0,(i%3-1)*28,44+(i//3)*25)
                mid = offset(sled.place,yaw,along,side,up)
                piece.pos,piece.yaw = mid,yaw
        start,pitch = offset(mid,yaw,-70),-90.
        if piece is not self.hand and piece.sled is None:    # ALTA_LOG_FALL: in the air, or along the slope
            mid,tilt = log_moves.place(self,piece)
            if tilt or mid is not piece.pos:
                start,pitch = log_moves.turned(mid,yaw,tilt)
        if piece.number is None:
            piece.number = self.spawn(LOG,start,yaw,(1.,1.,.7))
        if piece.number is not None:
            move(self.w,piece.number,start,yaw,pitch)
            log_holder.buttons(self,piece)

    def load_of(self,n):
        return [p for p in self.logs if p.sled==n]

    def holds(self,n):
        return big_sled.HOLDS if big_sled.is_it(self.p.up.get(n)) else log_holder.most(self.p.up.get(n),CAPACITY)

    def nearest_log(self,reach=290):
        return min((p for p in self.logs if p.number is not None and p is not self.hand
                    and p.sled is None and not prompts.skips(self.w,p.number) and self.near(p.pos,reach)),default=None,key=lambda p:distance(self.g.feet(),p.pos))

    def nearby_sled(self):
        return min((n for n,k in self.p.up.items() if (k in log_holder.keys(self,SLED) or big_sled.is_it(k)) and n in self.w.things and not prompts.skips(self.w,n)
                    and self.near(self.w.things[n].place,355)), default=None,
                    key=lambda n:distance(self.g.feet(),self.w.things[n].place))

    def pull(self):
        sled = self.w.things.get(self.tow)
        if sled is None:
            self.tow = None
            return
        p,q = self.g.feet(),sled.place
        d = distance(p,q)
        if d<260:
            return
        if d>610 or abs(p[2]-q[2])>240:
            self.tow = None
            self.note("Sled released")
            return
        angle = math.degrees(math.atan2(p[1]-q[1],p[0]-q[0]))
        dest = self.ground(offset(p,angle,-255))
        if dest[2] < terrain.LOWEST_GROUND or abs(dest[2]-q[2])>70:
            self.tow = None
            self.note("Sled caught on rough ground")
            return
        self.w.move_thing(self.tow,dest,angle)
        for piece in self.load_of(self.tow):
            self.render(piece)

    def carry(self,piece):
        self.hand = piece
        piece.sled = None
        anim = getattr(self.server,"body_anim",None)
        if anim and getattr(anim,"wanted",0):
            self.slot = anim.wanted
            anim.select(0)
        self.render(piece)
        self.note("F load or drop  |  Shift+F drop beside sled")

    def put(self,n):
        piece = self.hand
        holder = log_holder.is_holder(self,n)
        if n is not None and len(self.load_of(n))>=self.holds(n):
            self.note("Log holder is full" if holder else f"Sled full  |  {self.holds(n)}/{self.holds(n)}")
            return
        self.hand = None
        if n is not None:
            log_holder.loaded(self,piece)
        piece.sled = n
        if n is None:
            piece.pos = self.ground(offset(self.g.feet(),self.yaw,154),16)
            piece.yaw = self.yaw+90
            log_moves.let_go(self,piece)
        self.render(piece)
        if self.slot:
            self.server.body_anim.select(self.slot)
            self.slot = None
        if holder:
            from . import sound                          # ALTA_SOUNDS
            sound.play(self.w,log_holder.SOUND)
            self.note("F puts a log in or takes one out")
            return
        self.note("Log dropped" if n is None else f"Loaded {len(self.load_of(n))}/{self.holds(n)}  |  Shift+F unload")

    def controls(self,buttons,yaw,blocked,down):
        self.yaw = yaw
        held = F in buttons
        press,self.held = held and not self.held,held
        if down:
            self.tow = None
            if self.hand:
                self.slot = None
                self.put(None)
        if blocked or down or self.w.player is None:
            return buttons
        n = self.nearby_sled()
        piece = self.nearest_log()
        active = self.hand or self.tow is not None or n is not None or piece
        holder = log_holder.is_holder(self,n)
        hint = ("F to release sled" if self.tow is not None else "" if self.hand else
                "F carry log  |  Axe to split" if piece else
                "F unhitch the sled" if n is not None and self.hitched is not None and self.hitched[0] == n else
                "F hitch to your horse  |  Shift+F unload" if n is not None and big_sled.is_it(self.p.up.get(n)) else
                "F puts a log in or takes one out" if holder else
                "F pull sled  |  Shift+F unload" if n is not None else "")
        if hint != self.last_hint and (hint or getattr(self.w, "aimed", None) is None):      # ALTA_PROMPTS: not again after a look aside
            self.last_hint = hint
            if hint and not press:
                self.g.say(hint) if prompts.on() and self.tow is None else self.note(hint)      # its button stands where the banner would
        if active and press:
            if self.tow is not None:
                self.tow = None
                self.note("Sled parked")
            elif self.hand:
                self.put(None if SHIFT in buttons else n)
            elif n is not None and (SHIFT in buttons or holder and not piece):
                cargo = self.load_of(n)
                if cargo:
                    self.carry(cargo[-1])
                else:
                    self.note("Log holder is empty" if holder else "Sled empty")
            elif piece:
                self.carry(piece)
            elif n is not None and big_sled.is_it(self.p.up.get(n)):
                big_sled.press(self,n)
            elif n is not None:
                self.tow = n
                self.note("Pulling sled  |  F release")
        if held and press:
            self.target = bool(active)
        if not held:
            self.target = False
        if self.hand or self.tow is not None:
            return [b for b in buttons if b not in (0,1,2,3,4,5,6,7,8,13,14,25,26,47,84)]
        return [b for b in buttons if b not in (25,47)] if self.target else buttons

    def dump(self):
        rows = []
        for p in self.logs:
            sled = self.w.things.get(p.sled)
            pos = self.ground(self.g.feet(),16) if p is self.hand and self.w.player else p.pos
            rows.append([list(pos),p.yaw,[p.step[0],p.step[1],p.step[2]],list(sled.place) if sled else None])
        return {"logs":rows,"fallen":dict(self.pending)}

    def restore(self,saved):
        if not isinstance(saved,dict):
            return
        self.pending = dict(saved.get("fallen",{}))
        for p in self.logs:
            self.hide(p)
        self.logs = []
        for pos,yaw,step,sled in saved.get("logs",[]):
            n = next((k for k,v in self.p.up.items() if sled and (v in log_holder.keys(self,SLED) or big_sled.is_it(v)) and k in self.w.things and
                      math.dist(self.w.things[k].place,sled)<2 and len(self.load_of(k))<self.holds(k)),None)
            self.logs.append(Piece(tuple(pos),yaw,list(step),sled=n))


