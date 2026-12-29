// Draws Lena's 3D model and moves it: which of its animations and expressions belong to what she's doing and how she
// feels, and the ones she does once in between (a nod, a wave). The app shows it (app.js), and tools/figure/preview.py
// shows the same thing in a browser on a computer.
//
// The model brings what it can (docs/development/Figure.md). An animation or expression it doesn't have is replaced by
// the nearest one it does, and hovering, leaning and nodding are done here, so even a model that can't move at all shows
// that she's listening or talking.
//
// A model can come without clothes, in which case it says so ("wears" in its extras) and has its outfits in files of their
// own (wardrobe.js). Nothing of it is drawn before it wears one. Its hair and its clothes move by themselves (sway.js).

import {
  AnimationMixer, Box3, DirectionalLight, GLTFLoader, Group, NeutralToneMapping, PerspectiveCamera, PMREMGenerator,
  Quaternion, RoomEnvironment, Scene, Vector3, WebGLRenderer,
} from './engine/three.min.js';
import { Makeup } from './makeup.js';
import { Sway } from './sway.js';
import { dress, finish, nameOf, undress } from './wardrobe.js';

// Android 11 came with web view 83, one version before these two, which the engine uses to notice what's no longer
// needed. There's one model for as long as the page lives, so nothing has to be noticed.
if (!globalThis.WeakRef) globalThis.WeakRef = class { constructor(it) { this.it = it; } deref() { return this.it; } };
if (!globalThis.FinalizationRegistry) globalThis.FinalizationRegistry = class { register() {} unregister() {} };

/** Which animation goes with what she's doing; "Idle" stands in for any that's missing. */
export const ANIMATIONS = { idle: 'Idle', listening: 'Listening', thinking: 'Thinking', talking: 'Talking', flying: 'Flying' };
/** The same while she's sitting, for a model that can do that sitting down. */
const SITTING = { listening: 'SitListening', thinking: 'SitThinking', talking: 'SitTalking' };
/** What she does once, sitting; anything else is only its expression then. */
const SEATED = { laugh: 'SitLaugh', giggle: 'SitLaugh' };
/** What stands in for a motion the model doesn't have. */
const NEAREST = {
  wave: 'greeting', greeting: 'wave', goodbye: 'greeting', giggle: 'laugh', clap: 'cheer', blowkiss: 'curtsy', eyeroll: 'shrug',
  handonheart: 'curtsy', shush: 'wink',
};
/** How she gets around, by the app's word for it (FigureTravel.kt); flying stands in for what the model can't do. */
const WAYS = { fly: 'Flying', walk: 'Walk', run: 'Run', tiptoe: 'Tiptoe', hop: 'Jump', climb: 'Climb' };
/** How fast she does it, against the model's own speed: at her size a stroll would take forever. */
const PACES = { walk: 1.7, run: 1.2, tiptoe: 1.3, climb: 1.5, hop: 1.5 };
const SIDEWAYS = 1.25; // how far she turns to the way she walks, in radians

const AWAKE_MS = 1000 / 30; // between two pictures while she's doing something
const IDLE_MS = 1000 / 20; // and while she isn't, to spare a display that shows her all day
const SLOW_MS = 1000 / 12; // slower than this for a while, and she's drawn less sharp, then less often
const REST_MS = 1000 / 4; // but never less often than this
const ASLEEP_MS = 1000 / 10; // she only breathes then
const SHARE = 0.25; // of the time, at most, goes to drawing her (see keepUp)
const FADE_S = 0.35; // from one animation to the next
const ROOM = 1.35; // how much bigger the picture is than she is, so there's room to move in it
const WIDER = 1.6; // and for a model with motions of its own for everything: it jumps, reaches up and lies down in it
const STIR_S = [40, 110]; // she turns over in her sleep after something between these
const SEAT_S = 45; // that long she sits the same way
const WAKING = 1.5; // how much faster she wakes up than the model takes for it: someone is waiting
const CHANGE = 0.45; // how far into a twirl she has other clothes on
const DAMP = 0.3; // how much of a look up is left to do for her head while she looks up already
const BEFORE = 0.4; // how far she sits in front of the photos she watches, as a part of the screen's shorter side
const ASIDE = 0.7; // how far from straight at them she sits, in radians, so there's more of her to see than her wings
const PAN_S = 20; // that often she looks the whole photo over, from side to side
const NECK = 1.1; // how far she can turn her head either way, and
const CHIN = 0.7; // how far she can lift it, in radians
const TURNING = { chest: 0.35, neck: 0.3, head: 0.35, spine003: 0.35, spine005: 0.3, spine006: 0.35 }; // what turns her head, and how much of the turn each takes
const PERCHED = 1.2; // how far she's turned to the side on the end of the clock, so her legs hang beside it, in radians
const LIFT = 0.95; // how far she lifts her lower wings there, off what she sits on, in radians
const SETTLE = 1.6; // how fast she lies down and gets up again
const BREATH_S = 4.5; // from one breath to the next while she's asleep
const NIGHT = 'brightness(0.4) sepia(1) hue-rotate(-35deg) saturate(1.5)'; // asleep she's as dim and warm as the night clock she lies on
const FINEST = 4; // the most dots she's drawn with, for each of the page's
const LEAST = 0.5; // the fewest dots she's drawn with on a slow display, for each of the page's
const VIVID = 'saturate(1.35) contrast(1.08)'; // see [sized]
const FEW = 230; // with fewer of the screen's dots than this across her picture, each has to count
const FAINT = 330; // and with fewer than this her face needs makeup
const LOOK_S = 2; // how long she wears an expression that comes without a motion
const THIGH = 0.02; // half as thick as her leg, as a part of the picture: she sits this far below her knees' middle

// How she lies asleep: on her side with her knees drawn up, facing the room, a hand under her cheek and her wings folded
// back. No model has to bring a motion for it. Each of these bones points somewhere ([toward]: the bone it's aimed with,
// and the way to it with her standing: to her left, up, and to the front) or turns by itself ([turn]: about which of
// those three, and how far, in radians). A bone the model doesn't have stays as it is.
const ASLEEP = [
  { bone: 'scapulal', turn: [0, 1, 0], by: 1 }, { bone: 'lowerscapulal', turn: [0, 1, 0], by: 1 },
  { bone: 'scapular', turn: [0, 1, 0], by: -1.4 }, { bone: 'lowerscapular', turn: [0, 1, 0], by: -1.4 },
  { bone: 'thigh01l', toward: 'shin01l', way: [0, -0.55, 1.2] }, { bone: 'shin01l', toward: 'footl', way: [-0.05, -0.8, -0.8] },
  { bone: 'thigh01r', toward: 'shin01r', way: [0, -0.8, 0.96] }, { bone: 'shin01r', toward: 'footr', way: [0, -0.8, -0.64] },
  { bone: 'upperarm01l', toward: 'forearm01l', way: [-0.2, -0.7, 0.6] }, { bone: 'forearm01l', toward: 'handl', way: [-0.1, 0.5, 0.5] },
  { bone: 'upperarm01r', toward: 'forearm01r', way: [0.2, -0.3, 0.8] }, { bone: 'forearm01r', toward: 'handr', way: [0.1, 0.9, 0.1] },
  { bone: 'neck', turn: [1, 0, 0], by: 0.12 }, { bone: 'head', turn: [1, 0, 0], by: 0.12 }, { bone: 'head', turn: [0, 0, 1], by: -0.15 },
];
// What she does about a ringing alarm, as [ASLEEP] has it: her hands over her ears, and both of them on the button of the
// stopwatch, which is beside her, on the viewer's left.
const FUSSES = {
  ears: [
    { bone: 'upperarm01l', toward: 'forearm01l', way: [0.95, 0.3, 0.15] }, { bone: 'forearm01l', toward: 'handl', way: [-0.85, 0.55, 0.05] },
    { bone: 'upperarm01r', toward: 'forearm01r', way: [-0.95, 0.3, 0.15] }, { bone: 'forearm01r', toward: 'handr', way: [0.85, 0.55, 0.05] },
  ],
  push: [
    { bone: 'spine01', turn: [1, 0, 0], by: 0.35 }, { bone: 'spine02', turn: [1, 0, 0], by: 0.3 }, { bone: 'head', turn: [1, 0, 0], by: -0.25 },
    { bone: 'upperarm01l', toward: 'forearm01l', way: [0.1, -1, 0.9] }, { bone: 'forearm01l', toward: 'handl', way: [-0.15, -0.8, 1] },
    { bone: 'upperarm01r', toward: 'forearm01r', way: [-0.1, -1, 0.9] }, { bone: 'forearm01r', toward: 'handr', way: [0.15, -0.8, 1] },
  ],
};
const OWN_FUSS = { ears: 'coverears', push: 'push' }; // the motions a model can have for them
const UPRIGHT = { roll: 0, turn: 0, side: 0, up: 0 }; // how she's turned outside of a show ([strike])
const PUSH_S = 0.9; // from one push to the next; the alarm gives way as often (Ringing.kt)
const a = new Vector3();
const EYES = /blink|wink|eyesclosed/; // the expressions that shut them
const AXES = { x: new Vector3(1, 0, 0), y: new Vector3(0, 1, 0), z: new Vector3(0, 0, 1) };
// On her right side, and a little forward, so her face shows and her knees come down on what she lies on.
const LYING = new Quaternion().setFromAxisAngle(AXES.x, 0.45).multiply(new Quaternion().setFromAxisAngle(AXES.z, Math.PI / 2));

/** A name as it's compared: Blender may put the armature's name in front ("Armature|Idle"), and people vary the case. */
export const plain = (name) => name.split('|').pop().replace(/[\s_.-]/g, '').toLowerCase();

/** A value on its way to another, the same whatever the time between two pictures. */
const toward = (now, goal, speed, dt) => now + (goal - now) * (1 - Math.exp(-speed * dt));

/**
 * How strongly each expression shows for how she feels. A feeling's own expression ("Grumpy") wins over the ones that
 * stand in for it ([has] says which there are). Something that just happened shows alone; otherwise tiredness goes over
 * her mood.
 */
export function faceFor(feelings, map, has) {
  const of = (kind, name) => {
    if (!name) return {};
    return has(name) ? { [name]: 1 } : (map[kind][name] ?? {});
  };
  const { moment, mood, energy } = feelings ?? {};
  if (moment) return of('moments', moment);
  const tired = of('energy', energy);
  const face = {};
  const rest = Object.keys(tired).length ? 0.5 : 1;
  for (const [name, amount] of Object.entries(of('moods', mood))) face[name] = amount * rest;
  for (const [name, amount] of Object.entries(tired)) face[name] = Math.max(face[name] ?? 0, amount);
  return face;
}

/**
 * Where she looks along the photo she watches after [time] seconds: 0 is its middle, where she looks most of the time,
 * 1 the side that's farther from her, and -1 the nearer one.
 */
export function along(time) {
  const part = (time % PAN_S) / PAN_S;
  return part < 0.5 || part > 0.95 ? 0 : part < 0.72 ? 1 : -1;
}

/**
 * How she's turned to watch a photo: her [body], away from the room, and her head on top of that, to the [side] and
 * [up], in radians. [x] and [y]: how far the middle of the screen is to the right of her and above her; [half]: how far
 * it is from there to the screen's sides, all as parts of its shorter side. [pan]: where she looks ([along]).
 */
export function watch({ x, y, half }, pan = 0) {
  const way = x < 0 ? -1 : 1;
  const off = (to) => Math.atan2(to, BEFORE); // from straight at the screen toward its middle
  const body = Math.PI - (ASIDE + off(Math.abs(x))) / 2;
  const to = Math.abs(x) + pan * half * 0.8;
  const side = Math.PI - off(to) - body;
  return {
    body: way * body,
    side: way * Math.min(NECK, Math.max(-NECK, side)),
    up: Math.min(CHIN, Math.max(0, Math.atan2(y, Math.hypot(to, BEFORE)))),
  };
}

/**
 * How she's turned on the end of something she sits on, the left (-1) or the right (1) one: her [body] to that side, and
 * her head back to the room, but for a look at what's over there now and then ([pan], as [along] has it).
 */
export function perched(aside, pan = 0) {
  return { body: aside * PERCHED, side: -aside * (pan > 0 ? 0 : 0.85), up: 0 };
}

/** Which way [name] looks: its own expression when the model has it, or what stands in for it ("looks" in faces.json). */
export function lookFor(name, map, has) {
  if (has(name)) return { [name]: 1 };
  return map.looks[name] ?? map.moments[name] ?? map.moods[name] ?? map.energy[name] ?? {};
}

export class Figure {
  constructor(canvas, { onLost = () => {} } = {}) {
    this.canvas = canvas;
    this.renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' });
    this.renderer.toneMapping = NeutralToneMapping; // keeps the model's own colors
    this.renderer.setClearAlpha(0);
    this.density = window.devicePixelRatio || 1; // of the screen's own dots
    // How many of hers she's drawn with: twice as many both ways, or her hair and the pattern of her wings turn grainy at an
    // inch tall. A display that can't keep up goes down from there ([keepUp]); see [sized] too.
    this.sharpness = Math.min(Math.max(2 * this.density, 2), FINEST);
    this.least = LEAST; // she's never drawn with fewer than this
    canvas.addEventListener('webglcontextlost', () => { this.stop(); onLost(); });

    this.scene = new Scene();
    const room = new PMREMGenerator(this.renderer);
    this.scene.environment = room.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environmentIntensity = 0.5;
    room.dispose();
    const sun = new DirectionalLight(0xffffff, 1);
    sun.position.set(1, 2, 3);
    this.scene.add(sun);
    this.camera = new PerspectiveCamera(25, 1, 0.1, 100);
    this.body = new Group(); // moved here; the model inside it is moved by its own animations
    this.scene.add(this.body);

    this.state = { doing: 'idle', feelings: null, heading: 0, shown: true, sits: false, watching: null, aside: 0, sleeps: false, fuss: null, wings: true, way: 'fly', aloft: false };
    this.once = null; // the animation she's doing once
    this.worn = null; // the expression that goes over how she feels for a moment: { name, until }
    this.tried = null; // what a rehearsal has her do: { clip, look }
    this.loud = 0; // how loud she's speaking, 0 to 1; below 0 when that isn't known
    this.shape = {}; // of her mouth: { wide, round, press }, each 0 to 1
    this.mouth = 0;
    this.lean = { side: 0, near: 0, turn: 0 };
    this.head = { side: 0, up: 0 }; // how far she turned her head by herself, on top of the animation
    this.posed = { ...UPRIGHT }; // how a show on her way in or out has all of her turned ([strike])
    this.striking = null; // and what she's turning to: { from, to, since, seconds }
    this.turned = []; // the bones that are turned on top of the animation, and how they were
    this.fussing = { ears: 0, push: 0 }; // how far she's in each of [FUSSES], 0 to 1
    this.sway = null; // what hangs on her and moves by itself
    this.outfit = null; // what she wears: { parts, hung, links }
    this.dressing = 0; // how many times she was told what to wear
    this.changing = null; // what she puts on during a twirl, and when: { put, at }
    this.rises = new Map(); // how much higher she has to be in a motion to sit on the same thing
    this.raised = 0;
    this.stirAt = 0;
    this.tucked = 0; // how far she's pulled in her skirt and lower wings ([tuck]), 0 to 1
    this.lying = 0; // how far she's lain down to sleep, 0 to 1
    this.time = 0;
    this.blinkAt = 2;
    this.late = 0; // for how long the pictures have come too late, in ms
    this.spent = 0; // on one picture lately, in ms
    this.rest = 0; // the least time between two pictures on a display that can't keep up, in ms
  }

  /** Loads the model at [url] in that [outfit]; throws, saying why, when it can't be shown. */
  async load(url, outfit = null) {
    const map = await (await fetch(new URL('./faces.json', import.meta.url))).json();
    const model = await this.fetch(url, 'the model');
    this.use(model, map);
    if (this.bare) {
      if (!outfit) throw new Error('the model has nothing to wear');
      await this.wear(outfit);
    }
    this.start();
  }

  /** The .glb at [url]; throws, saying that about [what], when it can't be had. */
  async fetch(url, what) {
    const answer = await fetch(url);
    if (!answer.ok) throw new Error(`${what} isn't there (${answer.status})`);
    return new GLTFLoader().parseAsync(await answer.arrayBuffer(), '').catch((error) => {
      throw new Error(`${what} can't be read (${error?.message ?? error})`);
    });
  }

  /** Puts on the outfit at [url]: with a twirl when there's someone to see it, else at once. */
  async wear(url) {
    const mine = ++this.dressing;
    const clothes = await this.fetch(url, 'the outfit');
    if (mine !== this.dressing) return; // she was told to wear another one meanwhile
    const put = () => this.putOn(clothes);
    const twirl = this.clips.get('twirl');
    const { shown, doing, sits } = this.state;
    if (!this.outfit || !this.running || !shown || !twirl || doing !== 'idle' || sits || this.asleep || this.tried) {
      this.changing = null;
      put();
      return;
    }
    this.begin('Twirl');
    this.animate();
    this.changing = { put, at: this.time + twirl.duration * CHANGE };
  }

  /** She has it on now. The joints it hangs on have to be the way they're made for that, so she stands still for it. */
  putOn(clothes) {
    const action = this.playing && this.mixer.clipAction(this.playing);
    const { playing } = this;
    const time = action?.time ?? 0;
    this.stay();
    this.mixer.stopAllAction();
    const { position, quaternion } = this.body;
    const was = { position: position.clone(), quaternion: quaternion.clone() };
    position.set(0, 0, 0);
    quaternion.identity();
    this.scene.updateMatrixWorld(true);
    if (this.outfit) {
      this.sway.remove(this.outfit.links);
      undress(this.outfit, this.skin);
    }
    this.outfit = dress(clothes, this.model, this.joints, this.skin);
    this.scene.updateMatrixWorld(true);
    this.outfit.links = this.outfit.hung.flatMap((bone) => this.sway.add(bone));
    position.copy(was.position);
    quaternion.copy(was.quaternion);
    this.model.visible = true;
    this.playing = null;
    this.animate();
    if (playing && this.playing === playing) this.mixer.clipAction(playing).time = time;
    this.mixer.update(0);
    this.scene.updateMatrixWorld(true);
    this.sway.still();
  }

  /** Takes a loaded model: its size, animations and expressions. */
  use(gltf, map) {
    this.map = map;
    const model = gltf.scene;
    this.expressions = new Map(); // an expression's name to where it is: [the mesh's weights, which one]
    this.named = new Map(); // and to its name as the model writes it
    this.shaped = []; // the parts that have expressions
    this.triangles = 0;
    this.model = model;
    this.joints = new Map(); // each by its name as the model writes it
    this.wings = []; // what's not there when she goes without wings
    this.props = []; // what she only holds now and then: her animations make it as small as nothing otherwise
    this.warm = false; // nothing of her was drawn yet
    let own = {}; // what the model says about itself
    let meshes = 0;
    model.traverse((part) => {
      if (part.isBone) this.joints.set(nameOf(part), part);
      if (part.userData.part === 'wings') this.wings.push(part);
      if (part.userData.wears) own = part.userData;
      if (!part.isMesh) return;
      if (part.material.name === 'skin') this.skin = part.material;
      if (part.material.name === 'hair') { // strands, without sorting them
        part.material.alphaToCoverage = true;
        part.material.transparent = true; // or the page shows through her face where a strand's edge lies over it
        part.material.depthWrite = true;
        part.renderOrder = -1; // before her wings and skirts
      }
      finish(part.material);
      meshes++;
      part.frustumCulled = false; // an animation can move her out of where she stood
      if (!part.isSkinnedMesh) this.props.push(part);
      this.triangles += (part.geometry.index ?? part.geometry.attributes.position).count / 3;
      const names = Object.keys(part.morphTargetDictionary ?? {});
      if (!names.some((name) => !/^\d+$/.test(name))) return; // no expressions: the pages of her book, say
      this.shaped.push(part);
      for (const [name, i] of Object.entries(part.morphTargetDictionary)) {
        const key = plain(name);
        if (!this.named.has(key)) this.named.set(key, name);
        if (!this.expressions.has(key)) this.expressions.set(key, []);
        this.expressions.get(key).push([part.morphTargetInfluences, i]);
      }
    });
    if (!meshes) throw new Error('there is nothing to see in the model');

    this.bare = own.wears === 'outfits';
    model.visible = !this.bare;
    this.room = this.bare ? WIDER : ROOM;

    // Centered and one unit tall or wide, whatever units it was made in. One that says how big it is saves the display
    // from looking at every point of it, and is as tall with its wings as without.
    const { stands, lies } = own;
    const box = stands ? new Box3(new Vector3(-stands.wide / 2, stands.low, -stands.deep / 2), new Vector3(stands.wide / 2, stands.high, stands.deep / 2))
      : new Box3().setFromObject(model, true);
    const size = box.getSize(new Vector3());
    const middle = box.getCenter(new Vector3());
    const whole = stands ? size.y : Math.max(size.x, size.y);
    if (!(whole > 0)) throw new Error('there is nothing to see in the model');
    model.position.sub(middle);
    const fitted = new Group();
    fitted.scale.setScalar(1 / whole);
    fitted.add(model);
    this.body.add(fitted);
    // Room around her for the animations and the hovering.
    this.camera.position.z = 0.5 * this.room / Math.tan((this.camera.fov / 2) * Math.PI / 180) + size.z / whole / 2;

    this.feet = -size.y / whole / 2;

    this.scene.updateMatrixWorld(true);
    this.sway = new Sway((name) => this.joints.get(name));
    this.sway.add(model);
    this.mixer = new AnimationMixer(model);
    this.mixer.addEventListener('finished', ({ action }) => {
      if (action.getClip() !== this.once) return;
      this.once = null;
      this.animate();
    });
    this.clips = new Map(gltf.animations.map((clip) => [plain(clip.name), clip]));
    this.neck = []; // what turns when she turns her head, from the bottom up
    model.traverse((part) => { if (part.isBone && plain(part.name) in TURNING) this.neck.push(part); });
    this.bones = new Map(); // each by its name, for [lie]
    model.traverse((part) => { if (part.isBone) this.bones.set(plain(part.name), part); });
    this.only = gltf.animations.length === 1 ? gltf.animations[0] : null;
    this.winks = new Map(gltf.animations.map((clip) => [clip, this.takeFace(clip)]));
    this.faces = new Map(); // the expressions the model can make, each with its shape keys
    for (const [face, ways] of Object.entries(map.faces)) {
      const way = ways.find((names) => names.some((n) => this.expressions.has(plain(n))));
      if (way) this.faces.set(face, way.flatMap((n) => this.expressions.get(plain(n)) ?? []));
    }
    const known = ['moods', 'energy', 'moments', 'looks'].flatMap((kind) => Object.keys(map[kind]));
    const taken = () => new Set([...this.faces.keys()].map(plain));
    for (const name of known) {
      if (!this.faces.has(name) && this.expressions.has(plain(name))) this.faces.set(name, this.expressions.get(plain(name)));
    }
    // And whatever else it brings, so a rehearsal shows it too.
    for (const [key, slots] of this.expressions) if (!taken().has(key)) this.faces.set(this.named.get(key), slots);
    this.amounts = new Map([...this.faces.keys()].map((name) => [name, 0]));
    // How much of the picture she takes, for the app to put her on the bottom edge of the screen or the top of a card.
    this.build = {
      feet: 0.5 + size.y / whole / this.room / 2,
      wide: Math.min(1, size.x / whole / this.room),
      ...this.findSeat(model),
      ...(lies && this.clips.has('sleep') ? this.liesOn(lies, middle, whole) : this.findBed(model)),
    };
    this.makeup = new Makeup(model, this.neck[this.neck.length - 1]);
    this.body.position.set(0, 0, 0);
    this.animate();
  }

  /**
   * Takes the expressions out of an animation (a wink in "Wink") and returns how strong each is at a time. Her face is
   * put together in [express] from several things at once, and the engine would write over it.
   */
  takeFace(clip) {
    const has = new Set(this.shaped.flatMap((part) => [part.name, part.uuid, part.parent?.name]));
    const shapes = clip.tracks.filter((track) => track.name.endsWith('.morphTargetInfluences') && has.has(track.name.slice(0, track.name.lastIndexOf('.'))));
    clip.tracks = clip.tracks.filter((track) => !shapes.includes(track));
    return shapes.flatMap((track) => {
      const whose = track.name.slice(0, track.name.lastIndexOf('.'));
      const parts = this.shaped.filter((part) => part.name === whose || part.uuid === whose || part.parent?.name === whose);
      return parts.length ? [{ parts, at: track.createInterpolant() }] : [];
    });
  }

  /**
   * Where the edge is that she sits on, for putting it on the top of a card: how far down the picture (0 to 1), under
   * her knees while she's sitting. And how far to the side of her middle, as a part of the picture, when she's turned
   * aside ([PERCHED]) and it's the end of something, with her legs hanging beside it. Null when the model can't sit.
   */
  findSeat(model) {
    const clip = this.clips.get('sit');
    if (!clip) return { seat: null, reach: null };
    const sitting = this.mixer.clipAction(clip).play();
    this.mixer.update(0);
    this.scene.updateMatrixWorld(true);
    const bones = [];
    model.traverse((part) => { if (part.isBone) bones.push(part); });
    // Not the ones in the middle of a limb, which only twist it, or smooth a fold.
    const those = (what) => bones.filter((bone) => what.test(plain(bone.name)) && !/helper|00\d/.test(plain(bone.name)));
    const knees = [/^(shin|calf|knee|lowerleg|leftleg|rightleg)/, /^(hip|pelvis)/].map(those).find((found) => found.length) ?? [];
    const at = knees.map((bone) => bone.getWorldPosition(new Vector3()));
    sitting.stop();
    const hips = this.joints.get('spine');
    const high = (name) => {
      const action = this.mixer.clipAction(this.clips.get(name)).play();
      this.mixer.update(0);
      this.scene.updateMatrixWorld(true);
      const { y } = hips.getWorldPosition(new Vector3());
      action.stop();
      return y;
    };
    if (hips && this.clips.has('sitcrosslegged')) this.rises.set(this.clips.get('sitcrosslegged'), high('sit') - high('sitcrosslegged'));
    if (at.length) this.bench = { y: at.reduce((sum, knee) => sum + knee.y, 0) / at.length - THIGH * this.room, front: Math.max(...at.map((knee) => knee.z)) };
    if (!at.length) return { seat: 0.62, reach: 0.1 };
    const mean = (of) => at.reduce((sum, knee) => sum + of(knee), 0) / at.length;
    return {
      seat: mean((knee) => this.inPicture(knee).y) + THIGH,
      reach: Math.max(0, mean((knee) => knee.z)) * 0.7 * Math.sin(PERCHED) / this.room, // under her thighs, short of the knees
    };
  }

  /** Where she lies in the picture, asleep: down to what she lies on ([bed]), and the [middle] of her from the left. */
  findBed(model) {
    this.lying = 1;
    this.mixer.update(0);
    this.pose(0);
    this.lie();
    this.scene.updateMatrixWorld(true);
    const box = new Box3().setFromObject(model, true);
    this.lying = 0;
    this.stay();
    this.body.quaternion.identity();
    const low = this.inPicture(new Vector3((box.min.x + box.max.x) / 2, box.min.y, 0));
    return { bed: low.y, middle: low.x };
  }

  /** The same for a model that says how it [lies] in its own motion for it, and in units of its own. */
  liesOn({ low, from, to }, middle, whole) {
    const at = this.inPicture(new Vector3(((from + to) / 2 - middle.x) / whole, (low - middle.y) / whole, 0));
    this.bed = (low - middle.y) / whole;
    return { bed: at.y, middle: at.x };
  }

  /** Where [point] is in the picture, from its top left corner, 0 to 1. */
  inPicture(point) {
    this.camera.updateMatrixWorld(true);
    this.camera.updateProjectionMatrix();
    const { x, y } = point.clone().project(this.camera);
    return { x: (1 + x) / 2, y: (1 - y) / 2 };
  }

  /** What the model has and what stands in for the rest, for the preview. */
  report() {
    const wanted = Object.values(ANIMATIONS);
    return {
      triangles: Math.round(this.triangles),
      animations: wanted.map((name) => ({ name, there: this.clips.has(plain(name)) })),
      expressions: Object.keys(this.map.faces).map((name) => ({ name, there: this.faces.has(name) })),
      extra: [...this.faces.keys()].filter((name) => !(name in this.map.faces)),
    };
  }

  /** What the app is told once she's ready: each motion with its length in seconds, her expressions, and her build. */
  abilities() {
    return {
      motions: [...this.clips.values()].map((clip) => ({ name: clip.name.split('|').pop(), seconds: clip.duration })),
      looks: [...this.named.values()],
      wings: this.wings.length > 0, // that she can go without
      ways: Object.entries(WAYS).filter(([, name]) => this.clips.has(plain(name))).map(([way]) => way),
      ...this.build,
    };
  }

  /**
   * What she's doing and how she feels: { doing, feelings: { mood, energy, moment }, heading, shown, sits, watching,
   * aside, sleeps, fuss }.
   * [heading]: which way she flies, -1 (left) to 1; [sits]: she's sitting on something. She sits down and gets up by
   * herself. [watching]: where the middle of the photos is that she watches, for [watch]; null when she doesn't.
   * [aside]: she sits on the end of something, the left (-1) or the right (1) one, with her legs hanging beside it; 0
   * when she doesn't. [sleeps]: she lies there asleep, unless someone talks to her. [fuss]: what she
   * does about a ringing alarm, one of [FUSSES], or null. [wings]: whether she has any today. [way]: how she gets around
   * while she's "flying", one of [WAYS]. [aloft]: there's nothing under her feet where she is.
   */
  show(state) {
    const was = this.state;
    this.state = { ...was, ...state };
    const { doing, sits, watching, aside } = this.state;
    const slept = was.sleeps && was.doing === 'idle' && !this.tried;
    for (const part of this.wings) part.visible = this.state.wings !== false;
    const appears = !was.shown || !this.told; // she's drawn from the start, before anyone sees her
    this.told = true;
    if (appears && doing === 'idle') { // she's there watching, sitting or asleep, instead of only turning to it now
      const { body, side, up } = watching ? watch(watching) : perched(aside);
      this.lean.turn = body;
      this.head = { side, up };
      this.lying = this.asleep && !this.sleepsWell ? 1 : 0;
      this.tucked = aside && !this.asleep ? 1 : 0;
      this.unsettled = true; // her hair and her skirt too
    }
    this.tint();
    if (doing !== was.doing && (doing === 'listening' || doing === 'flying')) this.once = null; // that can't wait
    if (doing === 'talking' && this.once && this.once === this.waking) { // her mouth is needed, and her hand is over it
      this.once = null;
      this.worn = null;
    }
    if (this.mixer) {
      if (appears && doing === 'idle') this.once = null; // sitting already
      else if (this.asleep && !slept && this.sleepsWell) this.begin('LieDown');
      else if (slept && !this.asleep && this.sleepsWell) this.rouse();
      else if (sits !== was.sits && doing !== 'flying' && was.doing !== 'flying' && !this.asleep) this.begin(sits ? 'SitDown' : 'StandUp');
      this.animate();
    }
    if (this.state.shown) this.start(); else this.stop();
  }

  /** Whether the model has a motion of its own for being asleep; else [lie] makes one. */
  get sleepsWell() {
    return this.clips.has('sleep');
  }

  /** She gets up from where she slept, and is quicker about it than somebody who wasn't called. */
  rouse() {
    this.roused = this.time;
    if (!this.clips.has('wakeup')) return;
    this.waking = this.clips.get('wakeup');
    this.begin('WakeUp');
  }

  /** Whether she's lying there asleep. */
  get asleep() {
    return this.state.sleeps && this.state.doing === 'idle' && !this.tried;
  }

  /**
   * How loud she's speaking right now, 0 to 1, or below 0 when nobody can tell; and the [shape] her mouth has with it:
   * { wide, round, press }.
   */
  level(loud, shape = {}) {
    this.loud = loud;
    this.shape = shape;
  }

  /**
   * Something she does once: the animation called [motion], with an expression ([look]) as long as it lasts; either can
   * be left out. While she's sitting it's only the expression: the motions begin and end standing.
   */
  act(motion, look) {
    if (!this.mixer) return;
    const named = motion && (this.clips.has(plain(motion)) ? motion : NEAREST[plain(motion)]);
    const name = named && (this.state.sits ? SEATED[plain(named)] : named);
    const clip = name && !this.changing ? this.clips.get(plain(name)) : null;
    if (look) this.worn = { name: look, until: this.time + (clip?.duration ?? LOOK_S) };
    if (clip) this.begin(name);
    this.animate();
  }

  /**
   * Somebody woke her: she stretches and yawns on her way up, while she's listening already. With "WakeUp" when the model
   * has it.
   */
  wake() {
    if (!this.mixer || this.state.doing === 'talking') return;
    if (this.sleepsWell) { // what the model has for it begins lying down, and she may have been asleep somewhere else
      if (this.roused > this.time - 1) return;
      this.waking = this.clips.get('stretch') ?? this.clips.get('yawn') ?? null;
    } else this.waking = this.clips.get('wakeup') ?? this.clips.get('yawn') ?? null;
    if (!this.waking) return;
    this.worn = { name: 'Sleepy', until: this.time + this.waking.duration };
    this.begin(this.waking.name);
    this.animate();
  }

  /** Turns her a little toward something for a moment, -1 (left) to 1: a touch on the screen, say. */
  glance(way) {
    this.glancing = { way, until: this.time + 1.6 };
  }

  /**
   * Turns all of her in [ms], on top of what she's doing, and keeps her so: her [roll] to the viewer's left, her [turn] to
   * their right, and her head's [side] and [up], in radians; what's left out is upright. More than once around is a
   * cartwheel. For how she comes and goes (FigureTravel.kt).
   */
  strike(pose = {}, ms = 0) {
    const from = { ...this.posed };
    for (const key of ['roll', 'turn']) { // the way she is, without the times she went around
      if (Math.abs(from[key]) > 1.5 * Math.PI) from[key] -= 2 * Math.PI * Math.round(from[key] / (2 * Math.PI));
    }
    this.striking = { from, to: { ...UPRIGHT, ...pose }, since: this.time, seconds: ms / 1000 };
    this.settle();
  }

  /** How she's turned at this moment of a show. */
  settle() {
    if (!this.striking) return;
    const { from, to, since, seconds } = this.striking;
    const t = seconds > 0 ? Math.min(1, (this.time - since) / seconds) : 1;
    const eased = t * t * (3 - 2 * t);
    for (const key of Object.keys(UPRIGHT)) this.posed[key] = from[key] + (to[key] - from[key]) * eased;
    if (t === 1 && Object.values(to).every((by) => !by)) this.striking = null;
  }

  /** The animation called [name] next, once. */
  begin(name) {
    const clip = this.clips.get(plain(name));
    if (!clip) return;
    if (this.playing === clip) this.playing = null; // from its start again
    this.once = clip;
  }

  /** For a rehearsal: this one animation or expression, over and over, until it's given another; none ends it. */
  attempt(motion, look) {
    if (!this.mixer) return;
    this.tried = motion || look ? { clip: this.clips.get(plain(motion ?? 'Idle')) ?? this.only, look } : null;
    this.once = null;
    this.worn = null;
    this.animate();
  }

  /** The animation for now: what she's doing, or while she isn't, sitting or how she feels ("Sleepy"); else "Idle". */
  clip() {
    if (this.tried) return this.tried.clip;
    if (this.once) return this.once;
    if (this.asleep) return this.clips.get('sleep') ?? this.clips.get('idle') ?? this.only; // without one, [lie] does the rest
    const { doing, sits, fuss, way, aloft } = this.state;
    if (fuss && this.clips.has(OWN_FUSS[fuss])) return this.clips.get(OWN_FUSS[fuss]);
    if (doing === 'flying' && this.clips.has(plain(WAYS[way] ?? ''))) return this.clips.get(plain(WAYS[way]));
    if (doing === 'idle' && sits && this.clips.has('sit')) return this.seated();
    if (doing === 'idle' && aloft && this.clips.has('hover')) return this.clips.get('hover');
    const names = [...(sits && SITTING[doing] ? [SITTING[doing]] : []), ANIMATIONS[doing]];
    if (this.state.doing === 'idle') {
      const { moment, energy, mood } = this.state.feelings ?? {};
      const strongest = Object.entries(this.feeling()).sort((a, b) => b[1] - a[1]).filter(([, amount]) => amount >= 0.5);
      names.unshift(...[moment, energy, mood].filter(Boolean), ...strongest.map(([name]) => name));
    }
    for (const name of [...names, 'Idle']) if (this.clips.has(plain(name))) return this.clips.get(plain(name));
    return this.only;
  }

  /** How she sits: up at the photos she watches, else by turns with her legs hanging and crossed. */
  seated() {
    const { watching, aside } = this.state;
    if (watching && this.clips.has('sitlookup')) return this.clips.get('sitlookup');
    const other = !aside && !watching && Math.floor(this.time / SEAT_S) % 3 === 2;
    return (other && this.clips.get('sitcrosslegged')) || this.clips.get('sit');
  }

  /** Her face for how she feels. */
  feeling() {
    return faceFor(this.state.feelings, this.map, (name) => this.faces.has(name));
  }

  /** Her face now: something that just happened goes over how she feels. */
  face() {
    const has = (name) => this.faces.has(name);
    if (this.tried) return this.tried.look ? lookFor(this.tried.look, this.map, has) : {};
    if (this.worn && this.time > this.worn.until) this.worn = null;
    if (this.state.fuss) return { ...lookFor('Annoyed', this.map, has), ...(this.state.fuss === 'ears' ? { Blink: 0.7 } : {}) };
    return this.worn ? lookFor(this.worn.name, this.map, has) : this.feeling();
  }

  /** Fades to the animation for now, if it isn't the one playing. */
  animate() {
    const clip = this.clip();
    if (clip === this.playing) return;
    if (this.playing) this.mixer.clipAction(this.playing).fadeOut(FADE_S);
    if (clip) {
      const action = this.mixer.clipAction(clip).reset();
      action.repetitions = clip === this.once ? 1 : Infinity;
      const { doing, way } = this.state;
      action.timeScale = clip === this.waking && plain(clip.name) === 'wakeup' && this.sleepsWell ? WAKING : doing === 'flying' && !this.tried && clip !== this.once ? PACES[way] ?? 1 : 1;
      action.clampWhenFinished = true; // it holds its last pose while the next one fades in
      action.fadeIn(this.playing ? FADE_S : 0).play();
    }
    this.playing = clip;
    this.changed = this.time;
  }

  start() {
    if (this.running || !this.mixer) return;
    this.running = true;
    this.last = performance.now();
    this.next = requestAnimationFrame((now) => this.frame(now));
  }

  stop() {
    this.running = false;
    cancelAnimationFrame(this.next);
  }

  frame(now) {
    if (!this.running) return;
    this.next = requestAnimationFrame((then) => this.frame(then));
    const calm = this.asleep && !this.once && (this.sleepsWell || this.lying > 0.99) ? ASLEEP_MS : this.state.doing === 'idle' && !this.once && !this.tried && !this.striking ? IDLE_MS : AWAKE_MS;
    const wait = Math.max(calm, this.rest, this.spent / SHARE);
    const since = now - this.last;
    if (since < wait - 4) return;
    this.last = now;
    this.keepUp(since, wait);
    this.step(Math.min(since / 1000, 0.25));
    this.draw();
    this.spent += (performance.now() - now - this.spent) * 0.2;
  }

  /**
   * Android runs all web views of an app on one thread, so the time that goes to her is taken from the dashboard behind
   * her, which would answer touches late or not at all. A display that can't keep up draws her with fewer dots, then
   * less often.
   */
  keepUp(since, wait) {
    this.late = since > Math.max(SLOW_MS, wait * 1.5) && since < 1000 ? this.late + since : 0;
    if (this.late < 3000) return;
    this.late = 0;
    if (this.sharpness > this.least) this.sharpness = Math.max(this.least, this.sharpness * 0.75);
    else this.rest = Math.min(REST_MS, Math.max(this.rest, SLOW_MS) * 1.5);
  }

  /** Moves her on by [dt] seconds. */
  step(dt) {
    this.time += dt;
    if (this.changing?.at <= this.time) {
      const { put } = this.changing;
      this.changing = null;
      put();
    }
    if (this.sleepsWell && this.asleep && !this.once) { // now and then she turns over
      if (!this.stirAt) this.stirAt = this.time + STIR_S[0] + Math.random() * (STIR_S[1] - STIR_S[0]);
      if (this.time > this.stirAt) {
        this.stirAt = 0;
        this.begin('SleepStir');
        this.animate();
      }
    }
    if (this.state.sits && !this.once && !this.tried && this.clip() !== this.playing) this.animate(); // another way to sit
    this.stay();
    // Asleep she's still but for her breath, once whatever she did before has faded out.
    this.mixer.update(!this.sleepsWell && this.lying > 0.99 && this.asleep && this.time > this.changed + 2 * FADE_S ? 0 : dt);
    // Not drawn while it's nothing to see, but for once, so it's ready when she takes it out.
    for (const part of this.props) part.visible = !this.warm || part.scale.x > 1e-4;
    this.pose(dt);
    this.turnHead();
    this.tuck();
    this.stir();
    this.lie();
    this.express(dt);
    this.hang(dt);
  }

  /** Her hair, her skirt and her jewels: they fall, swing, and are blown back when she's fast. */
  hang(dt) {
    this.scene.updateMatrixWorld(true);
    const { doing, heading, way, sits } = this.state;
    const { wind, chains } = this.sway;
    if (!chains.length) return;
    const fast = doing !== 'flying' ? null : way === 'fly' ? [-0.7 * heading, 0.35, -0.7] : way === 'walk' || way === 'run' ? [-0.3 * heading, 0, 0] : null;
    const air = sits || this.asleep ? 0.01 : 0.04; // or a breath of air, hardly any where she has settled down
    a.set(...(fast ?? [air * Math.sin(this.time * 0.9), 0, 0.75 * air * Math.sin(this.time * 1.3)]));
    wind.lerp(a, 1 - Math.exp(-4 * dt));
    const { y } = this.body.position;
    this.sway.floor = this.asleep && this.bed !== undefined ? { y: this.bed, front: Infinity }
      : sits && this.bench ? { y: this.bench.y + y - this.raised, front: this.state.aside ? Infinity : this.bench.front }
        : doing === 'flying' || this.state.aloft ? null : { y: this.feet, front: Infinity };
    if (this.unsettled) {
      this.unsettled = false;
      this.sway.still();
    }
    this.sway.step(dt);
  }

  /** Puts back the bones that were turned on top of an animation: one that's holding still leaves them as they are. */
  stay() {
    for (const { part, was } of this.turned) part.quaternion.copy(was);
    this.turned = [];
  }

  /** Hovering, and leaning the way she flies, toward whoever she listens to, and with her own words. */
  pose(dt) {
    const { doing, heading, aside } = this.state;
    const pan = along(this.time);
    const watching = doing !== 'idle' || this.asleep ? null : this.state.watching ? watch(this.state.watching, pan) : aside ? perched(aside, pan) : null;
    const own = this.playing && plain(this.playing.name) === plain(ANIMATIONS[doing]); // the model's animation says it already
    const goal = { side: 0, near: 0, turn: 0 };
    const { way } = this.state;
    if (doing === 'flying' && way === 'climb') goal.turn = Math.PI; // her back to the room
    else if (doing === 'flying' && way !== 'fly' && way !== 'hop' && this.clips.has('walk')) goal.turn = SIDEWAYS * Math.sign(heading);
    else if (doing === 'flying') Object.assign(goal, { side: (way === 'hop' ? 0 : -0.35) * heading, turn: 0.5 * heading });
    else if (doing === 'listening' && !own) Object.assign(goal, { near: 0.14, side: 0.08 });
    else if (this.state.fuss === 'push') Object.assign(goal, { turn: -1.05, near: 0.06 + 0.1 * Math.max(0, Math.sin(this.time * 2 * Math.PI / PUSH_S)) });
    else if (this.state.fuss === 'ears') goal.side = 0.07 * Math.sin(this.time * 9);
    else if (watching) goal.turn = watching.body;
    else if (this.glancing?.until > this.time) goal.turn = 0.6 * this.glancing.way;
    else if (doing === 'thinking' && !own) goal.turn = 0.35 * Math.sin(this.time * 0.9);
    for (const key of Object.keys(goal)) this.lean[key] = toward(this.lean[key], goal[key], watching && key === 'turn' ? 2 : 5, dt); // a big turn takes its time
    // Slowly, the way people look at a picture.
    this.head.side = toward(this.head.side, watching?.side ?? 0, watching ? 1.6 : 5, dt);
    this.head.up = toward(this.head.up, (watching?.up ?? 0) * (this.playing === this.clips.get('sitlookup') ? DAMP : 1), watching ? 1.6 : 5, dt);
    const talking = doing === 'talking' && !own ? this.mouth : 0;
    this.settle();
    this.body.rotation.set(this.lean.near + talking * 0.06, this.lean.turn + this.posed.turn, this.lean.side + this.posed.roll);
    // What she sits on doesn't move, and one that can stand and fly by itself doesn't have to be seen floating.
    this.hover = toward(this.hover ?? 1, this.state.sits || this.bare ? 0 : 1, 3, dt);
    this.raised = toward(this.raised, this.rises.get(this.playing) ?? 0, 6, dt);
    this.body.position.y = Math.sin(this.time * 1.7) * 0.02 * this.hover + talking * 0.03 + this.raised;
    this.body.position.z = this.lean.near;
    for (const name of Object.keys(FUSSES)) this.fussing[name] = toward(this.fussing[name], this.state.fuss === name ? 1 : 0, 7, dt); // [stir] leaves out what the model does itself
    this.body.position.x = -0.1 * this.fussing.push; // a step closer to it
    this.tucked = toward(this.tucked, aside && doing === 'idle' && !this.asleep ? 1 : 0, 3, dt);
    if (this.sleepsWell) return;
    const goes = this.lying + Math.sign((this.asleep ? 1 : 0) - this.lying) * SETTLE * dt;
    this.lying = this.asleep ? Math.min(1, Math.max(this.lying, goes)) : Math.max(0, Math.min(this.lying, goes));
  }

  /**
   * Turns her head ([head]) on top of what the animation does with it. Her chest takes part of it, and her wings with
   * it: at her size her head alone wouldn't be seen to move.
   */
  turnHead() {
    const side = this.head.side + this.posed.side;
    const up = this.head.up + this.posed.up;
    if (!this.neck.length || Math.abs(side) + Math.abs(up) < 0.005) return;
    const whole = this.neck.reduce((sum, part) => sum + TURNING[plain(part.name)], 0);
    for (const part of this.neck) {
      const share = TURNING[plain(part.name)] / whole;
      const turn = new Quaternion().setFromAxisAngle(AXES.y, side * share);
      this.turnBone(part, turn.multiply(new Quaternion().setFromAxisAngle(AXES.x, -up * share)));
    }
  }

  /** Turns a bone about her body's own axes, on top of how it is, [part] of the way. */
  turnBone(bone, turn, part = 1) {
    if (!this.turned.some((it) => it.part === bone)) this.turned.push({ part: bone, was: bone.quaternion.clone() });
    // The bone itself is turned about its parent's axes.
    const inside = this.body.getWorldQuaternion(new Quaternion()).invert().multiply(bone.parent.getWorldQuaternion(new Quaternion()));
    const own = inside.clone().invert().multiply(turn).multiply(inside).multiply(bone.quaternion);
    bone.quaternion.slerp(own, part);
  }

  /** Points [bone], up to the next one ([end]), the way that [to] makes of the way it points now: to her left, up, to the front. */
  aim(bone, end, to, part) {
    const now = end.getWorldPosition(new Vector3()).sub(bone.getWorldPosition(new Vector3()));
    now.applyQuaternion(this.body.getWorldQuaternion(new Quaternion()).invert()).normalize();
    this.turnBone(bone, new Quaternion().setFromUnitVectors(now, to(now.clone()).normalize()), part);
  }

  /** On the end of the clock her skirt lies on top of it and her lower wings are up, so they don't hang over the digits. */
  tuck() {
    if (this.tucked < 0.005) return;
    for (const [name, bone] of this.bones) {
      const side = name.endsWith('l') ? 1 : -1;
      if (/^lower(scapula|(front|mid|tail|inner)1[lr])/.test(name)) this.turnBone(bone, new Quaternion().setFromAxisAngle(AXES.z, side * LIFT), this.tucked);
      const end = name.startsWith('skirt') && bone.children.find((part) => part.isBone);
      if (end) this.aim(bone, end, (way) => way.setY(Math.max(way.y, -0.4)), this.tucked);
    }
  }

  /** Puts her in a pose ([ASLEEP], [FUSSES]), [part] of the way from how she is. */
  take(pose, part) {
    for (const { bone: name, toward: to, way, turn, by } of pose) {
      const bone = this.bones.get(name);
      const end = to && this.bones.get(to);
      if (bone && turn) this.turnBone(bone, new Quaternion().setFromAxisAngle(new Vector3(...turn), by), part);
      else if (bone && end) this.aim(bone, end, () => new Vector3(...way), part);
    }
  }

  /** What she does about a ringing alarm. */
  stir() {
    for (const [name, part] of Object.entries(this.fussing)) if (part > 0.005 && !this.clips.has(OWN_FUSS[name])) this.take(FUSSES[name], part);
  }

  /** Lies her down to sleep, as far as she has ([lying]), and has her breathe there. */
  lie() {
    if (!this.lying) return;
    const part = this.lying * this.lying * (3 - 2 * this.lying); // slow at both ends
    const breath = Math.sin(this.time * 2 * Math.PI / BREATH_S);
    this.take(ASLEEP, part);
    for (const [name, bone] of this.bones) { // her wings rise and fall with it
      const side = name.endsWith('l') ? 1 : -1;
      if (/^(lower)?scapula/.test(name)) this.turnBone(bone, new Quaternion().setFromAxisAngle(AXES.y, side * 0.06 * breath), part);
    }
    const chest = this.bones.get('chest');
    if (chest) this.turnBone(chest, new Quaternion().setFromAxisAngle(AXES.x, 0.025 * breath), part);
    this.body.quaternion.slerp(LYING, part);
    this.body.position.y *= 1 - part;
  }

  /** Her face: how she feels, blinking, her mouth, and what the animation itself does with it. */
  express(dt) {
    const face = { ...this.face() };
    const { doing } = this.state;
    const talking = this.tried ? this.tried.clip === this.clips.get('talking') : doing === 'talking';

    const known = this.loud >= 0 && !this.tried;
    const made = Math.max(0, Math.sin(this.time * 17) * 0.5 + Math.sin(this.time * 7.3) * 0.4); // no sound to go by
    const shape = known ? this.shape : { wide: Math.max(0, Math.sin(this.time * 5.1)) * made, round: Math.max(0, -Math.sin(this.time * 5.1)) * made };
    this.mouth = toward(this.mouth, talking ? (known ? this.loud : made) : 0, 25, dt);
    if (this.mouth > 0.005) face.MouthOpen = this.mouth;
    if (talking) {
      face.MouthWide = shape.wide ?? 0;
      face.MouthRound = shape.round ?? 0;
      face.MouthPress = shape.press ?? 0;
      if (this.map.smiling.some((name) => face[name] > 0.5)) face.MouthSmile = 0.35; // she talks with a smile
    }

    if (this.time > this.blinkAt + 0.16) this.blinkAt = this.time + 2 + Math.random() * 4;
    const blinking = this.time > this.blinkAt && this.tried?.look !== 'Blink';
    if (blinking || this.asleep) face.Blink = 1;

    for (const name of this.faces.keys()) {
      const speed = name === 'Blink' ? 40 : name === 'MouthOpen' ? 60 : name.startsWith('Mouth') ? 30 : 6;
      this.amounts.set(name, toward(this.amounts.get(name), face[name] ?? 0, speed, dt));
    }
    for (const part of this.shaped) part.morphTargetInfluences.fill(0);
    // What the animations themselves do with her face (a wink, a yawn), as far as each is faded in. A whole face of
    // their own takes the place of how she feels; only her mouth stays with her words.
    let shut = 0;
    let whole = 0;
    for (const [clip, faces] of this.winks) {
      const action = faces.length ? this.mixer.existingAction(clip) : null;
      const strength = action?.isRunning() ? action.getEffectiveWeight() : 0;
      if (!strength) continue;
      for (const { parts, at } of faces) {
        const amounts = at.evaluate(action.time);
        for (const { morphTargetInfluences: weights, morphTargetDictionary: names } of parts) {
          let all = 0;
          for (const [name, i] of Object.entries(names)) {
            const key = plain(name);
            const amount = amounts[i] * strength;
            if (!amount || (talking && key.startsWith('mouth'))) continue;
            weights[i] += amount;
            if (EYES.test(key)) shut = Math.max(shut, amount);
            else if (!key.startsWith('mouth')) all += amount;
          }
          whole = Math.max(whole, all);
        }
      }
    }
    const left = { eyes: 1 - Math.min(1, shut), face: 1 - Math.min(1, whole) };
    // Two expressions can share a shape key: they add up, and never past what the model was made for.
    for (const [name, slots] of this.faces) {
      const amount = this.amounts.get(name) * (name === 'Blink' ? left.eyes : name.startsWith('Mouth') ? 1 : left.face); // not twice shut
      if (amount) for (const [weights, i] of slots) weights[i] = Math.min(1, weights[i] + amount);
    }
  }

  /**
   * Her picture is [across] wide. An inch of a TV has so few dots that she's only about 45 of them tall there. Drawn with
   * just those, the pattern of her wings and her dress runs together into something pale, so she's drawn with twice as
   * many both ways, and a bit more color for what still runs together. That's next to no work at that size, so a slow
   * display draws her less often there, instead of blurred.
   */
  sized(across) {
    if (this.across === across) return;
    this.across = across;
    const few = across * this.density < FEW;
    if (few) this.sharpness = 2 * this.density;
    this.least = few ? 2 * this.density : LEAST;
    this.color = few ? VIVID : '';
    this.makeup?.wear(across * this.density < FAINT ? across * this.density : null);
    this.tint();
  }

  /** Colors her picture: as dim as the night clock while she's asleep, or stronger where she's small. */
  tint() {
    this.canvas.style.filter = this.asleep ? NIGHT : this.color ?? '';
  }

  draw() {
    const { clientWidth: w, clientHeight: h } = this.canvas;
    if (!w || !h) return;
    this.sized(w);
    if (this.drawn !== `${w}x${h}@${this.sharpness}`) {
      this.drawn = `${w}x${h}@${this.sharpness}`;
      this.renderer.setPixelRatio(this.sharpness);
      this.renderer.setSize(w, h, false);
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
    }
    this.makeup?.update(this.camera, this.amounts?.get('Blink') ?? 0);
    this.renderer.render(this.scene, this.camera);
    this.warm = true;
  }
}
