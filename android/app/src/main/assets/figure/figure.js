// Draws Lena's 3D model and moves it: which of its animations and expressions belong to what she's doing and how she
// feels. The app shows it (app.js), and tools/figure/preview.py shows the same thing in a browser on a computer.
//
// The model brings what it can (docs/development/Figure.md). An animation or expression it doesn't have is replaced by
// the nearest one it does, and hovering, leaning and nodding are done here, so even a model that can't move at all shows
// that she's listening or talking.

import {
  AnimationMixer, Box3, DirectionalLight, GLTFLoader, Group, NeutralToneMapping, PerspectiveCamera, PMREMGenerator,
  RoomEnvironment, Scene, Vector3, WebGLRenderer,
} from './engine/three.min.js';

// Android 11 came with web view 83, one version before these two, which the engine uses to notice what's no longer
// needed. There's one model for as long as the page lives, so nothing has to be noticed.
if (!globalThis.WeakRef) globalThis.WeakRef = class { constructor(it) { this.it = it; } deref() { return this.it; } };
if (!globalThis.FinalizationRegistry) globalThis.FinalizationRegistry = class { register() {} unregister() {} };

/** Which animation goes with what she's doing; "Idle" stands in for any that's missing. */
export const ANIMATIONS = { idle: 'Idle', listening: 'Listening', thinking: 'Thinking', talking: 'Talking', flying: 'Flying' };

const AWAKE_MS = 1000 / 30; // between two pictures while she's doing something
const IDLE_MS = 1000 / 20; // and while she isn't, to spare a display that shows her all day
const SLOW_MS = 1000 / 12; // slower than this for a while, and she's drawn less sharp, then less often
const REST_MS = 1000 / 4; // but never less often than this
const SHARE = 0.25; // of the time, at most, goes to drawing her (see keepUp)
const FADE_S = 0.35; // from one animation to the next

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

export class Figure {
  constructor(canvas, { onLost = () => {} } = {}) {
    this.canvas = canvas;
    this.renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' });
    this.renderer.toneMapping = NeutralToneMapping; // keeps the model's own colors
    this.renderer.setClearAlpha(0);
    this.sharpness = Math.min(window.devicePixelRatio || 1, 2);
    canvas.addEventListener('webglcontextlost', () => { this.stop(); onLost(); });

    this.scene = new Scene();
    const room = new PMREMGenerator(this.renderer);
    this.scene.environment = room.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environmentIntensity = 0.55;
    room.dispose();
    const sun = new DirectionalLight(0xffffff, 1.6);
    sun.position.set(1, 2, 3);
    this.scene.add(sun);
    this.camera = new PerspectiveCamera(25, 1, 0.1, 100);
    this.body = new Group(); // moved here; the model inside it is moved by its own animations
    this.scene.add(this.body);

    this.state = { doing: 'idle', feelings: null, heading: 0, size: 1, shown: true };
    this.loud = 0; // how loud she's speaking, 0 to 1; below 0 when that isn't known
    this.mouth = 0;
    this.lean = { side: 0, near: 0, turn: 0 };
    this.time = 0;
    this.blinkAt = 2;
    this.late = 0; // for how long the pictures have come too late, in ms
    this.spent = 0; // on one picture lately, in ms
    this.rest = 0; // the least time between two pictures on a display that can't keep up, in ms
  }

  /** Loads the model at [url]; throws, saying why, when it can't be shown. */
  async load(url) {
    const map = await (await fetch(new URL('./faces.json', import.meta.url))).json();
    const answer = await fetch(url);
    if (!answer.ok) throw new Error(`the model isn't there (${answer.status})`);
    const model = await new GLTFLoader().parseAsync(await answer.arrayBuffer(), '').catch((error) => {
      throw new Error(`the model can't be read (${error?.message ?? error})`);
    });
    this.use(model, map);
    this.start();
  }

  /** Takes a loaded model: its size, animations and expressions. */
  use(gltf, map) {
    this.map = map;
    const model = gltf.scene;
    this.expressions = new Map(); // an expression's name to where it is: [the mesh's weights, which one]
    this.triangles = 0;
    let meshes = 0;
    model.traverse((part) => {
      if (!part.isMesh) return;
      meshes++;
      part.frustumCulled = false; // an animation can move her out of where she stood
      this.triangles += (part.geometry.index ?? part.geometry.attributes.position).count / 3;
      for (const [name, i] of Object.entries(part.morphTargetDictionary ?? {})) {
        const key = plain(name);
        if (!this.expressions.has(key)) this.expressions.set(key, []);
        this.expressions.get(key).push([part.morphTargetInfluences, i]);
      }
    });
    if (!meshes) throw new Error('there is nothing to see in the model');

    // Centered and one unit tall or wide, whatever units it was made in.
    const box = new Box3().setFromObject(model, true);
    const size = box.getSize(new Vector3());
    const middle = box.getCenter(new Vector3());
    const whole = Math.max(size.x, size.y);
    if (!(whole > 0)) throw new Error('there is nothing to see in the model');
    model.position.sub(middle);
    const fitted = new Group();
    fitted.scale.setScalar(1 / whole);
    fitted.add(model);
    this.body.add(fitted);
    // Room around her for the animations and the hovering.
    this.camera.position.z = 0.5 * 1.35 / Math.tan((this.camera.fov / 2) * Math.PI / 180) + size.z / whole / 2;

    this.mixer = new AnimationMixer(model);
    this.clips = new Map(gltf.animations.map((clip) => [plain(clip.name), clip]));
    this.only = gltf.animations.length === 1 ? gltf.animations[0] : null;
    this.faces = new Map(); // the expressions the model can make, each with its shape keys
    for (const [face, ways] of Object.entries(map.faces)) {
      const way = ways.find((names) => names.some((n) => this.expressions.has(plain(n))));
      if (way) this.faces.set(face, way.flatMap((n) => this.expressions.get(plain(n)) ?? []));
    }
    for (const name of ['moods', 'energy', 'moments'].flatMap((kind) => Object.keys(map[kind]))) {
      if (!this.faces.has(name) && this.expressions.has(plain(name))) this.faces.set(name, this.expressions.get(plain(name)));
    }
    this.amounts = new Map([...this.faces.keys()].map((name) => [name, 0]));
    this.animate();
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

  /**
   * What she's doing and how she feels: { doing, feelings: { mood, energy, moment }, heading, size, shown }. [heading]:
   * which way she flies, -1 (left) to 1; [size]: how big she's shown, as a part of the canvas.
   */
  show(state) {
    this.state = { ...this.state, ...state };
    if (this.mixer) this.animate();
    if (this.state.shown) this.start(); else this.stop();
  }

  /** How loud she's speaking right now, 0 to 1, or below 0 when nobody can tell. */
  level(loud) {
    this.loud = loud;
  }

  /** The animation for now: what she's doing, or while she isn't, how she feels ("Sleepy"); else "Idle". */
  clip() {
    const names = [ANIMATIONS[this.state.doing]];
    if (this.state.doing === 'idle') {
      const { moment, energy, mood } = this.state.feelings ?? {};
      const strongest = Object.entries(this.face()).sort((a, b) => b[1] - a[1]).filter(([, amount]) => amount >= 0.5);
      names.unshift(...[moment, energy, mood].filter(Boolean), ...strongest.map(([name]) => name));
    }
    for (const name of [...names, 'Idle']) if (this.clips.has(plain(name))) return this.clips.get(plain(name));
    return this.only;
  }

  face() {
    return faceFor(this.state.feelings, this.map, (name) => this.faces.has(name));
  }

  /** Fades to the animation for now, if it isn't the one playing. */
  animate() {
    const clip = this.clip();
    if (clip === this.playing) return;
    if (this.playing) this.mixer.clipAction(this.playing).fadeOut(FADE_S);
    if (clip) this.mixer.clipAction(clip).reset().fadeIn(this.playing ? FADE_S : 0).play();
    this.playing = clip;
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
    const wait = Math.max(this.state.doing === 'idle' ? IDLE_MS : AWAKE_MS, this.rest, this.spent / SHARE);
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
    if (this.sharpness > 0.5) this.sharpness = Math.max(0.5, this.sharpness * 0.75);
    else this.rest = Math.min(REST_MS, Math.max(this.rest, SLOW_MS) * 1.5);
  }

  /** Moves her on by [dt] seconds. */
  step(dt) {
    this.time += dt;
    this.mixer.update(dt);
    this.pose(dt);
    this.express(dt);
  }

  /** Hovering, and leaning the way she flies, toward whoever she listens to, and with her own words. */
  pose(dt) {
    const { doing, heading } = this.state;
    const own = this.playing && plain(this.playing.name) === plain(ANIMATIONS[doing]); // the model's animation says it already
    const goal = { side: 0, near: 0, turn: 0 };
    if (doing === 'flying') Object.assign(goal, { side: -0.35 * heading, turn: 0.5 * heading });
    else if (doing === 'listening' && !own) Object.assign(goal, { near: 0.14, side: 0.08 });
    else if (doing === 'thinking' && !own) goal.turn = 0.35 * Math.sin(this.time * 0.9);
    for (const key of Object.keys(goal)) this.lean[key] = toward(this.lean[key], goal[key], 5, dt);
    const talking = doing === 'talking' && !own ? this.mouth : 0;
    this.body.rotation.set(this.lean.near + talking * 0.06, this.lean.turn, this.lean.side);
    this.body.position.y = Math.sin(this.time * 1.7) * 0.02 + talking * 0.03;
    this.body.position.z = this.lean.near;
  }

  /** Her face: how she feels, blinking, and her mouth. */
  express(dt) {
    const face = this.face();
    const { doing } = this.state;

    const known = this.loud >= 0;
    const made = Math.max(0, Math.sin(this.time * 17) * 0.5 + Math.sin(this.time * 7.3) * 0.4); // no sound to go by
    this.mouth = toward(this.mouth, doing === 'talking' ? (known ? this.loud : made) : 0, 25, dt);
    if (this.mouth > 0.005) face.MouthOpen = this.mouth;

    if (this.time > this.blinkAt + 0.16) this.blinkAt = this.time + 2 + Math.random() * 4;
    const blinking = this.time > this.blinkAt;

    for (const [name, slots] of this.faces) {
      const goal = name === 'Blink' ? (blinking ? 1 : 0) : (face[name] ?? 0);
      const speed = name === 'Blink' ? 40 : name === 'MouthOpen' ? 60 : 6;
      this.amounts.set(name, toward(this.amounts.get(name), goal, speed, dt));
      for (const [weights, i] of slots) weights[i] = 0;
    }
    // Two expressions can share a shape key: they add up, and never past what the model was made for.
    for (const [name, slots] of this.faces) {
      for (const [weights, i] of slots) weights[i] = Math.min(1, weights[i] + this.amounts.get(name));
    }
  }

  draw() {
    const { clientWidth: w, clientHeight: h } = this.canvas;
    if (!w || !h) return;
    const sharpness = this.sharpness * Math.max(this.state.size, 0.5); // no more dots than are seen
    if (this.drawn !== `${w}x${h}@${sharpness}`) {
      this.drawn = `${w}x${h}@${sharpness}`;
      this.renderer.setPixelRatio(sharpness);
      this.renderer.setSize(w, h, false);
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
    }
    this.renderer.render(this.scene, this.camera);
  }
}
