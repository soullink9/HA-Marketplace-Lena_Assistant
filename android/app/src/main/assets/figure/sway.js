// What hangs on Lena and moves by itself: her hair, her skirts, and the chains and drops on them. The model says which
// joints those are ("sway" in a joint's extras, docs/development/Figure.md); how they move is worked out here, picture
// by picture, so they also answer to her being turned, blown along or sat down, which no animation knows about.
//
// Each joint is a small weight at the end of a stick. The stick would like to point the way it does while she's standing
// (that's how her clothes were made to fall), gravity and wind pull at the weight, and her body is in its way.

import { Quaternion, Vector3 } from './engine/three.min.js';

const STEP = 1 / 60; // seconds; always the same, or a slow display would have other cloth than a fast one
const MOST = 4; // steps for one picture; for what's left of a longer gap it all just comes to rest
const RESTS = 4; // how fast that is: most of the way in half a second
const GRAVITY = 9.8;
const CALM = 0.02; // seconds between pictures below which nothing is worked out

/**
 * What's in the way of what hangs: from one joint of her body to the next, how thick there, and how far to her left, up
 * and to the front of those joints its middle is, in meters.
 */
const BODY = {
  legL: ['thigh.L', 'shin.L', 0.096, 0.064, [0, 0, 0.018]], legR: ['thigh.R', 'shin.R', 0.096, 0.064, [0, 0, 0.018]],
  calfL: ['shin.L', 'foot.L', 0.06, 0.036, [0.006, 0, -0.024]], calfR: ['shin.R', 'foot.R', 0.06, 0.036, [-0.006, 0, -0.024]],
  hips: ['thigh.L', 'thigh.R', 0.1, 0.1, [0, 0, 0.005]], chest: ['spine.002', 'spine.004', 0.1, 0.1, [0, 0, 0.055]],
  throat: ['spine.004', 'spine.006', 0.055, 0.055, [0, 0, 0]], head: ['spine.006', null, 0.118, 0.118, [0, 0.085, 0]],
  armL: ['upper_arm.L', 'forearm.L', 0.05, 0.036, [0, 0, 0]], armR: ['upper_arm.R', 'forearm.R', 0.05, 0.036, [0, 0, 0]],
};
// What a part can hit; [side] is known for her thighs only.
const HITS = {
  skirt: ['legL', 'legR', 'calfL', 'calfR', 'hips'],
  hair: ['head', 'throat', 'chest', 'armL', 'armR'],
};

// Her hands, the same way. A skirt doesn't bump into them, or it would never come to rest against her fingers: where one
// lies on it, the cloth goes in under it, toward her body.
const HANDS = {
  handL: ['hand.L', 'f_middle.03.L', 0.026, 0.02, [0, 0, 0]], handR: ['hand.R', 'f_middle.03.R', 0.026, 0.02, [0, 0, 0]],
  wristL: ['forearm.L', 'hand.L', 0.03, 0.026, [0, 0, 0]], wristR: ['forearm.R', 'hand.R', 0.03, 0.026, [0, 0, 0]],
};
const DEEP = 0.12; // cloth that's farther out than this past a hand hangs by itself, in meters
const WIDE = 0.1; // and so does what's this far to the side of it; in between it goes in less and less
const SOFT = 0.07; // how much of the way in or out it goes in one step
const SNUG = 0.004; // between a hand and the cloth under it

const LEGS = ['legL', 'legR'];
const NEAR = 0.16; // of what's this close to a leg at rest it's known which side it belongs on, in meters
const REACH = 0.3; // and how far it can be on the wrong one
const BESIDE = 0.7; // this much of a leg's thickness off its middle, it hangs down beside the leg instead of behind it
const GRIP = 0.5; // how much of its speed cloth or hair loses in one step on what it lies on

const a = new Vector3();
const out = new Vector3();
const b = new Vector3();
const c = new Vector3();
const force = new Vector3();
const free = new Vector3();
const foot = new Vector3();
const hand = new Vector3();
const turn = new Quaternion();
const size = new Vector3();
const where = new Vector3();
const down = new Vector3(0, -1, 0);

/** The nearest point to [p] on the line from [from] to [to], into [out]; returns how far along it is. */
function along(p, from, to, out) {
  out.subVectors(to, from);
  const long = out.lengthSq();
  const t = long > 0 ? Math.min(1, Math.max(0, (a.subVectors(p, from).dot(out)) / long)) : 0;
  out.multiplyScalar(t).add(from);
  return t;
}

/** The way straight out from the middle of [it] to [p]. */
function offAxis(p, it) {
  const line = it.to.clone().sub(it.from).normalize();
  const off = p.clone().sub(it.from);
  return off.addScaledVector(line, -off.dot(line));
}

export class Sway {
  /** [bone]: finds a joint of her body by its name. She has to be standing the way the model does at rest. */
  constructor(bone) {
    this.bone = bone;
    this.chains = [];
    this.wind = new Vector3(); // in parts of gravity
    this.floor = null; // what she sits or lies on: { y, front } in the picture's units, or null
    this.left = 0;
    this.solids = new Map();
    for (const [name, [from, to, thick, thin, off]] of Object.entries({ ...BODY, ...HANDS })) {
      const start = bone(from);
      const end = to && bone(to);
      if (!start || (to && !end)) continue;
      const shift = new Vector3(...off).applyQuaternion(start.getWorldQuaternion(new Quaternion()).invert());
      this.solids.set(name, { start, end, shift, thick, thin, from: new Vector3(), to: new Vector3(), facing: new Quaternion() });
    }
    this.hands = Object.keys(HANDS).filter((name) => this.solids.has(name)).map((name) => this.solids.get(name));
  }

  /** Takes the joints under [root] that hang; call it while she stands at rest. */
  add(root) {
    root.updateWorldMatrix(true, true);
    this.place();
    const links = [];
    const find = (part) => {
      const own = part.isBone && part.userData.sway;
      if (own) links.push(this.link(part, own));
      for (const child of part.children) find(child);
    };
    find(root);
    this.chains.push(...links); // from the top down, which is the order they have to be worked out in
    return links;
  }

  remove(links) {
    this.chains = this.chains.filter((link) => !links.includes(link));
  }

  link(bone, own) {
    const tail = new Vector3(...(own.tail ?? [0, own.length, 0]));
    const scale = bone.getWorldScale(size).x;
    const head = bone.getWorldPosition(new Vector3());
    const end = tail.clone().applyMatrix4(bone.matrixWorld);
    const straight = end.clone().sub(head).normalize();
    // The pull that, together with gravity, holds it the way it hangs while she stands: seen from its parent.
    const pull = straight.multiplyScalar(own.stiff + own.fall).addScaledVector(down, -own.fall);
    pull.applyQuaternion(bone.parent.getWorldQuaternion(turn).invert());
    const hits = (HITS[own.hits] ?? []).filter((name) => this.solids.has(name)).map((name) => {
      const it = this.solids.get(name);
      const t = along(end, it.from, it.to, b);
      const room = b.distanceTo(end) / scale;
      const thick = it.thick + (it.thin - it.thick) * t + own.radius;
      // Which side of her leg it's on, seen from the leg: a skirt in front stays in front when she sits down or kicks.
      const side = LEGS.includes(name) ? offAxis(end, it) : null;
      const near = side && side.length() / scale < NEAR;
      return {
        it,
        less: Math.min(1, room / thick), // what lies closer than that at rest may stay there
        side: near ? side.normalize().applyQuaternion(it.start.getWorldQuaternion(turn).invert()) : null,
      };
    });
    return {
      bone, tail, tuck: own.hits === 'skirt' ? new Vector3() : null, length: tail.length(), way: tail.clone().normalize(), rest: bone.quaternion.clone(), pull, hits,
      keep: 1 - own.drag, fall: own.fall, light: own.light ?? 1, radius: own.radius, now: end.clone(), was: end.clone(), before: end.clone(),
    };
  }

  /** Where her body is now. */
  place() {
    for (const it of this.solids.values()) {
      it.start.matrixWorld.decompose(it.from, it.facing, size);
      a.copy(it.shift).multiplyScalar(size.x).applyQuaternion(it.facing);
      it.from.add(a);
      if (it.end) it.to.setFromMatrixPosition(it.end.matrixWorld).add(a);
      else it.to.copy(it.from);
    }
  }

  /** As if everything had hung like this for a while: after she was put somewhere else, say. */
  still() {
    for (const link of this.chains) {
      link.bone.quaternion.copy(link.rest);
      link.bone.updateMatrix();
      link.bone.matrixWorld.multiplyMatrices(link.bone.parent.matrixWorld, link.bone.matrix);
      link.now.copy(link.tail).applyMatrix4(link.bone.matrixWorld);
      link.was.copy(link.now);
      link.tuck?.set(0, 0, 0);
    }
  }

  /** Moves everything on by [dt] seconds; the joints of her body must be where they belong already. */
  step(dt) {
    if (!this.chains.length) return;
    this.place();
    const skipped = Math.max(0, this.left + dt - STEP * MOST);
    const rested = 1 - Math.exp(-RESTS * skipped);
    this.left = Math.min(this.left + dt, STEP * MOST);
    let steps = Math.floor(this.left / STEP + 0.001);
    this.left -= steps * STEP;
    if (dt < CALM && !steps) steps = 0;
    for (let i = 0; i < Math.max(steps, 1); i++) for (const link of this.chains) this.move(link, i < steps, i ? 0 : rested);
  }

  /** [rested]: how far it has come to rest already, before this step. */
  move(link, goes, rested) {
    const { bone, now, was } = link;
    const parent = bone.parent.matrixWorld;
    parent.decompose(where, turn, size); // it's up to date: the joints are worked out from the top down
    const facing = turn;
    const scale = size.x;
    const length = link.length * scale;
    const head = c.copy(bone.position).applyMatrix4(parent);
    if (goes) {
      force.copy(link.pull).applyQuaternion(facing).addScaledVector(down, link.fall).addScaledVector(this.wind, link.light);
      if (rested) {
        was.lerp(now, rested);
        b.subVectors(now, was); // how fast it still is
        a.subVectors(now, head).normalize().lerp(out.copy(force).normalize(), rested).normalize();
        now.copy(head).addScaledVector(a, length);
        was.subVectors(now, b);
      }
      b.copy(now);
      now.addScaledVector(a.subVectors(now, was), link.keep).addScaledVector(force, GRAVITY * STEP * STEP * scale);
      was.copy(b);
    }
    this.hold(now, head, length);
    free.copy(now);
    let lies = false;
    let nearest = Infinity; // of her body, and there ([foot])
    for (let i = 0; i < link.hits.length; i++) {
      const { it, less, side } = link.hits[i];
      const t = along(now, it.from, it.to, b);
      const thick = ((it.thick + (it.thin - it.thick) * t) + link.radius) * less * scale;
      const far = a.subVectors(now, b).length();
      if (far < nearest) {
        nearest = far;
        foot.copy(b);
      }
      if (side && t > 0.02 && t < 0.98 && far < REACH * scale) {
        out.copy(side).applyQuaternion(it.facing);
        const front = a.dot(out);
        if (front < 0) {
          const beside = a.addScaledVector(out, -front).length(); // [a] now goes straight to the side of her leg
          if (beside >= thick) continue; // it hangs down next to it, as cloth does that slid off
          if (beside > thick * BESIDE) now.addScaledVector(a, thick / beside - 1); // almost: the rest of the way
          else now.addScaledVector(out, thick - front); // it slipped behind her leg: back around it
          this.hold(now, head, length);
          lies = true;
          continue;
        }
      }
      if (far < thick && far > 1e-6) {
        now.copy(b).addScaledVector(a, thick / far);
        this.hold(now, head, length);
        lies = true;
      }
    }
    if (this.floor && now.y < this.floor.y && now.z < this.floor.front) {
      if (this.floor.y - now.y <= this.floor.front - now.z) now.y = this.floor.y;
      else now.z = this.floor.front; // it hangs over the edge
      this.hold(now, head, length);
      lies = true;
    }
    // Being moved out of the way isn't a push: it goes on no faster than before, and what lies on something comes to rest.
    if (lies) was.add(a.subVectors(now, free)).lerp(now, GRIP);
    // Under her hands only what's seen of it goes in, and softly: its weight knows nothing of them, so they can't shake it.
    if (link.tuck) {
      force.set(0, 0, 0);
      if (nearest < Infinity) for (const it of this.hands) this.under(now, it, scale, link.radius, force);
      if (goes) link.tuck.lerp(force, SOFT);
    }
    // Turned from the way it is at rest to the way its weight is.
    turn.multiply(link.rest);
    b.copy(now);
    if (link.tuck) b.add(link.tuck);
    a.subVectors(b, head).normalize().applyQuaternion(force4.copy(turn).invert());
    bone.quaternion.copy(link.rest).multiply(force4.setFromUnitVectors(link.way, a));
    bone.updateMatrix();
    bone.matrixWorld.multiplyMatrices(parent, bone.matrix);
  }

  /** How far a bit of skirt at [now] has to go in, toward the nearest of her body ([foot]), to lie under her hand or wrist [it]: [to], if that's farther than it was. */
  under(now, it, scale, radius, to) {
    const t = along(now, it.from, it.to, hand);
    if (a.subVectors(now, hand).lengthSq() > (DEEP * DEEP + WIDE * WIDE) * scale * scale) return;
    out.subVectors(now, foot);
    const far = out.length();
    if (far < 1e-6) return;
    out.multiplyScalar(1 / far);
    hand.sub(foot);
    const depth = hand.dot(out); // how far out her hand is on the same way
    const over = far - depth + (it.thick + (it.thin - it.thick) * t + SNUG + radius / 2) * scale;
    const beside = hand.addScaledVector(out, -depth).length();
    if (depth <= 0 || over <= 0 || over >= DEEP * scale || beside >= WIDE * scale) return;
    const part = Math.min(1, 2 * (1 - beside / (WIDE * scale))) * Math.min(1, 3 * (1 - over / (DEEP * scale)));
    const go = Math.min(over, depth * 0.6) * part;
    if (go * go > to.lengthSq()) to.copy(out).multiplyScalar(-go);
  }

  /** Back to the end of its stick. */
  hold(now, head, length) {
    const far = a.subVectors(now, head).length();
    if (far > 1e-6) now.copy(head).addScaledVector(a, length / far);
  }
}
const force4 = new Quaternion();
