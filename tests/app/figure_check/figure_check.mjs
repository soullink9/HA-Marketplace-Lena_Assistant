// Checks which expressions go with how she feels and which motion comes next (assets/figure/figure.js and faces.json), and
// that she gives way on a slow display. Run by run.sh, in Node.
import { readdirSync, readFileSync } from 'node:fs';
import { AnimationMixer, GLTFLoader, Group, WebGLRenderer } from './figure/engine/three.min.js';
import { ANIMATIONS, Figure, along, faceFor, lookFor, perched, plain, watch } from './figure/figure.js';
import { Sway } from './figure/sway.js';

let failures = 0;
const check = (ok, what) => {
  console.log((ok ? 'ok    ' : 'FAIL  ') + what);
  if (!ok) failures++;
};
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const map = JSON.parse(readFileSync(new URL('./figure/faces.json', import.meta.url)));
const none = () => false;

check([AnimationMixer, GLTFLoader, WebGLRenderer].every((part) => typeof part === 'function'), 'the bundled engine loads');
check(['Armature|Mouth Open', 'mouth_open', 'MouthOpen'].every((name) => plain(name) === 'mouthopen'), 'names are compared without the armature, spaces and case');

check(same(faceFor({ mood: 'Grumpy', energy: 'Steady' }, map, none), { Annoyed: 0.8 }), 'grumpy looks annoyed');
check(same(faceFor({ mood: 'Grumpy', energy: 'Steady' }, map, (name) => name === 'Grumpy'), { Grumpy: 1 }), "unless the model has its own expression for it");
check(same(faceFor({ mood: 'Cheerful', energy: 'Drained' }, map, none), { Happy: 0.4, Sleepy: 0.7 }), 'tiredness goes over her mood');
check(same(faceFor({ mood: 'Cheerful', energy: 'Drained', moment: 'Worried' }, map, none), { Worried: 1 }), 'something that just happened shows alone');
check([null, {}, { mood: 'Unheard of', energy: 'New', moment: 'Other' }].every((f) => same(faceFor(f, map, none), {})), 'a feeling nobody knows leaves her face as it is');

// The page has to run in the web view a Shield may still have, Chrome 83's, and Node knows more than that one.
const page = new URL('./figure/', import.meta.url);
const newer = /\.(at|replaceAll|findLast|findLastIndex)\(|\?\?=|\|\|=|&&=|\b(hasOwn|structuredClone)\(|\bstatic \{/;
check(readdirSync(page).filter((name) => name.endsWith('.js')).every((name) => !newer.test(readFileSync(new URL(name, page), 'utf8'))), 'the page uses nothing that older web views lack');

const faces = Object.keys(map.faces);
const used = ['moods', 'energy', 'moments'].flatMap((kind) => Object.values(map[kind]));
used.push(...Object.values(map.looks));
check(used.every((face) => Object.entries(face).every(([name, amount]) => faces.includes(name) && amount > 0 && amount <= 1)), 'every feeling uses expressions a model can have');

check(same(lookFor('Surprised', map, (name) => name === 'Surprised'), { Surprised: 1 }) && lookFor('Surprised', map, none).Curious === 1, 'a look that comes with her words, too');
check(map.smiling.every((name) => name in map.faces || name in map.moods || name in map.moments), 'she smiles while talking for feelings she has');

// What she does next, with a model that has every motion: only their names and lengths matter here.
const her = Object.assign(Object.create(Figure.prototype), {
  map, time: 0, state: { doing: 'idle', feelings: null, shown: true, sits: false }, faces: new Map(), once: null, worn: null, tried: null,
  canvas: { style: {} }, lean: {}, told: true, wings: [], rises: new Map(),
  clips: new Map([...Object.values(ANIMATIONS), 'Nod', 'Sit', 'SitDown', 'StandUp'].map((name) => [plain(name), { name, duration: 2 }])),
  mixer: { clipAction: () => ({ reset() { return this; }, fadeIn() { return this; }, fadeOut() {}, play() {} }) },
  start() {}, stop() {},
});
const doing = (change) => { change(); return her.playing.name; };
const over = () => { her.once = null; her.animate(); };
check(doing(() => her.act('Nod', 'Smug')) === 'Nod' && doing(over) === 'Idle', 'a nod is done once');
check(her.face().Smug === 1 && (her.time = 3, same(her.face(), {})), 'with its expression as long as it lasts');
check(doing(() => her.show({ sits: true })) === 'SitDown' && doing(over) === 'Sit', 'she sits down before she sits');
check(doing(() => her.act('Nod')) === 'Sit', 'sitting, she keeps to her seat');
check(doing(() => her.show({ sits: false, doing: 'listening' })) === 'StandUp' && doing(over) === 'Listening', 'she gets up when someone talks to her');
check(doing(() => { her.act('Nod'); her.show({ doing: 'flying' }); }) === 'Flying', "a flight doesn't wait for a nod");
check(doing(() => her.attempt('Nod', 'Proud')) === 'Nod' && doing(() => her.attempt()) === 'Flying', 'a rehearsal goes over everything, and leaves it as it was');

// On the clock: sitting on one of its ends by day, and asleep on it at night.
for (const [aside, name] of [[-1, 'left'], [1, 'right']]) {
  const { body, side } = perched(aside);
  check(Math.sin(body) * aside > 0.8 && Math.cos(body + side) > 0.9, `on the ${name} end of the clock her legs hang beside it, and she looks at the room`);
}
her.show({ doing: 'idle', sits: false, feelings: null });
over();
her.clips.set('yawn', { name: 'Yawn', duration: 3 });
check(doing(() => { her.show({ doing: 'listening' }); her.wake(); }) === 'Yawn' && doing(() => her.show({ doing: 'thinking' })) === 'Yawn' && doing(over) === 'Thinking',
  'woken, she stretches and yawns while she listens');
check(doing(() => { her.show({ doing: 'listening' }); her.wake(); }) === 'Yawn' && doing(() => her.show({ doing: 'talking' })) === 'Talking' && !her.worn, 'and stops when she speaks');
check(doing(() => her.wake()) === 'Talking', "she doesn't begin with it while she's speaking");
her.clips.set('wakeup', { name: 'WakeUp', duration: 3 });
check(doing(() => { her.show({ doing: 'listening' }); her.wake(); }) === 'WakeUp', "with the model's own motion for it when there's one");
her.clips.delete('wakeup');
her.show({ doing: 'idle' });
over();
check(doing(() => her.show({ sits: true, sleeps: true })) === 'Idle' && her.asleep && her.canvas.style.filter.includes('brightness'), 'at night she lies down there, dim');
her.show({ shown: false, sits: false, sleeps: false });
check(doing(() => her.show({ shown: true, sits: true, aside: 1 })) === 'Sit' && her.lean.turn > 1, "when she appears she's sitting there already");
her.show({ sits: true, aside: 0, sleeps: true });
check(doing(() => her.show({ doing: 'listening', sits: false, sleeps: false })) === 'StandUp' && !her.asleep && her.canvas.style.filter === '', 'and is awake, in her own colors, when someone talks to her');

// A model with motions of its own for what's made up for the others.
her.show({ doing: 'idle', sits: false, sleeps: false, aside: 0 });
over();
for (const name of ['Sleep', 'LieDown', 'WakeUp', 'Stretch', 'SitListening', 'SitCrossLegged', 'SitLookUp', 'SitLaugh', 'Walk', 'Climb', 'Jump', 'Hover', 'CoverEars', 'Wave', 'Laugh']) {
  her.clips.set(plain(name), { name, duration: 2 });
}
check(doing(() => her.show({ sits: true, sleeps: true })) === 'LieDown' && doing(over) === 'Sleep', 'with a motion for it she lies down before she sleeps');
check(doing(() => { her.show({ doing: 'listening', sits: false, sleeps: false }); her.wake(); }) === 'WakeUp' && doing(over) === 'Listening', 'and gets up from there when someone talks to her');
her.time += 5;
check(doing(() => her.wake()) === 'Stretch', 'woken somewhere else she only stretches: she was never lying here');
over();
her.time = 0;
check(doing(() => her.show({ sits: true })) === 'SitDown' && doing(over) === 'SitListening', 'she listens sitting down');
check(doing(() => her.show({ doing: 'idle' })) === 'Sit' && doing(() => { her.time = 100; her.animate(); }) === 'SitCrossLegged', 'and sits another way now and then');
check(doing(() => her.act('Laugh')) === 'SitLaugh' && doing(over) === 'SitCrossLegged' && doing(() => her.show({ watching: { x: 0, y: 0, half: 1 } })) === 'SitLookUp', 'laughs there, and looks up at the photos');
her.show({ sits: false, watching: null });
over();
check(['walk', 'climb', 'hop', 'fly', 'run'].map((way) => doing(() => her.show({ doing: 'flying', heading: 1, way }))).join() === 'Walk,Climb,Jump,Flying,Flying', 'she gets around as she is told, or flies where the model has nothing for it');
check(doing(() => her.show({ doing: 'idle', aloft: true })) === 'Hover' && doing(() => her.show({ aloft: false, fuss: 'ears' })) === 'CoverEars', 'she hovers where nothing is under her, and holds her ears');
her.show({ fuss: null });
check(doing(() => her.act('Greeting')) === 'Wave' && doing(over) === 'Idle', "a motion that isn't there has the nearest one stand in");

// Shows on her way in and out turn all of her, on top of what she's doing.
const turned = Object.assign(Object.create(Figure.prototype), { time: 0, posed: { roll: 0, turn: 0, side: 0, up: 0 }, striking: null });
const after = (seconds) => { turned.time += seconds; turned.settle(); return turned.posed; };
turned.strike({ roll: 4 * Math.PI, side: 0.5 }, 1000);
check(after(0).roll === 0 && Math.abs(after(0.5).roll - 2 * Math.PI) < 0.01 && Math.abs(after(0.6).roll - 4 * Math.PI) < 0.01 && turned.posed.side === 0.5, 'a cartwheel goes all the way around, in its time');
turned.strike({}, 300);
check(Math.abs(turned.posed.roll) < 0.01 && same(after(0.4), { roll: 0, turn: 0, side: 0, up: 0 }) && !turned.striking, "and she's upright after it without going back around");
turned.strike({ roll: Math.PI });
check(turned.posed.roll === Math.PI, 'without any time for it she starts out upside down');

// Watching the photos: from the left, from the right, from right under their middle, on a wide screen and a tall one.
const seconds = Array.from({ length: 400 }, (_, i) => i / 10);
check(seconds.filter((at) => along(at) === 0).length > 200 && [1, -1].every((way) => seconds.some((at) => along(at) === way)),
  'she looks at the middle of a photo most of the time, and over to both sides now and then');
for (const [at, name] of [[{ x: 0.5, y: 0.45, half: 0.8 }, 'left'], [{ x: -0.5, y: 0.45, half: 0.8 }, 'right'], [{ x: 0, y: 0.45, half: 0.9 }, 'middle'], [{ x: -0.3, y: 0.6, half: 0.5 }, 'right of a tall screen']]) {
  const looks = [0, 1, -1].map((pan) => watch(at, pan));
  check(looks.every(({ body, side }) => Math.cos(body) < -0.5 && Math.cos(body + side) < -0.25), `from the ${name} she never looks back at the room`);
  const [middle, far, near] = looks.map(({ body, side }) => Math.sin(body + side));
  const way = at.x < 0 ? -1 : 1;
  check(way * far > way * middle && way * middle > way * near && looks.every(({ up }) => up > 0.2), 'she looks up at the photo, and along it');
}

// Drawn on a display that takes [each] ms for a picture, for a minute.
const display = (each) => {
  const drawn = Object.assign(Object.create(Figure.prototype), { late: 0, rest: 0, sharpness: 1, least: 0.5 });
  for (let time = 0; time < 60_000; time += Math.max(each, 50, drawn.rest)) drawn.keepUp(Math.max(each, 50, drawn.rest), Math.max(50, drawn.rest));
  return drawn;
};
const [quick, slow] = [display(20), display(300)];
check(quick.sharpness === 1 && quick.rest === 0, 'a display that keeps up draws her sharp and smooth');
check(slow.sharpness === 0.5 && slow.rest === 250, 'a slow one draws her less sharp, then less often, so the dashboard gets its turn');
const sized = (across, density) => {
  const drawn = Object.assign(Object.create(Figure.prototype), { late: 0, rest: 0, sharpness: 2, density, state: {}, canvas: { style: {} } });
  drawn.sized(across);
  for (let i = 0; i < 100; i++) drawn.keepUp(300, 50);
  return drawn;
};
check(sized(30, 2).sharpness === 4 && sized(30, 2).rest === 250 && !sized(30, 2).canvas.style.filter, "on a TV she keeps her dots, and her own colors");
check(sized(240, 1).sharpness === 0.5 && !sized(240, 1).canvas.style.filter, "on a tablet she's as she was");

// Her skirt comes to rest when she sits: a row of strips, some on top of her thighs and some that slide off beside them.
{
  const joints = new Map();
  const joint = (name, parent, at, sway) => {
    const bone = Object.assign(new Group(), { isBone: true, name });
    bone.position.set(...at);
    if (sway) bone.userData.sway = { tail: [0, -0.17, 0], stiff: 0.2, fall: 0.8, drag: 0.1, radius: 0.012, hits: 'skirt' };
    parent.add(bone);
    joints.set(name, bone);
    return bone;
  };
  const body = joint('spine', new Group(), [0, 0, 0]);
  for (const [side, x] of [['L', 0.1], ['R', -0.1]]) {
    const thigh = joint(`thigh.${side}`, body, [x, 0, 0]);
    joint(`foot.${side}`, joint(`shin.${side}`, thigh, [0, -0.45, 0]), [0, -0.45, 0]);
  }
  for (let i = 0; i <= 24; i++) {
    const x = -0.24 + 0.02 * i;
    joint(`end${i}`, joint(`strip${i}`, body, [x, -0.02, 0.12], true), [0, -0.17, 0], true);
  }
  const skirt = new Sway((name) => joints.get(name));
  skirt.add(body);
  for (const side of ['L', 'R']) {
    joints.get(`thigh.${side}`).rotation.x = -Math.PI / 2;
    joints.get(`shin.${side}`).rotation.x = Math.PI / 2;
  }
  skirt.floor = { y: -0.09, front: 0.45 };
  let most = 0;
  for (let i = 0; i < 400; i++) {
    const before = skirt.chains.map((link) => link.now.clone());
    body.updateWorldMatrix(true, true);
    skirt.step(1 / 20);
    if (i >= 200) most = Math.max(most, ...skirt.chains.map((link, k) => link.now.distanceTo(before[k])));
  }
  check(most < 0.004, `her skirt lies still ten seconds after she sat down (it moves ${(most * 1000).toFixed(1)} mm)`);
}

// A skirt lies under a hand that's on it, and never bumps into it: it hangs in front of her leg, and her hand comes to rest there.
{
  const joints = new Map();
  const joint = (name, parent, at) => {
    const bone = Object.assign(new Group(), { isBone: true, name });
    bone.position.set(...at);
    parent.add(bone);
    joints.set(name, bone);
    return bone;
  };
  const body = joint('spine', new Group(), [0, 0, 0]);
  for (const [side, x] of [['L', 0.1], ['R', -0.1]]) joint(`foot.${side}`, joint(`shin.${side}`, joint(`thigh.${side}`, body, [x, 0, 0]), [0, -0.45, 0]), [0, -0.45, 0]);
  const hand = joint('hand.L', body, [0.1, -0.1, 0.6]); // held out in front of her
  joint('f_middle.03.L', hand, [0, -0.12, 0]);
  const strip = joint('strip', body, [0.1, 0, 0.2]);
  strip.userData.sway = { tail: [0, -0.17, 0], stiff: 0.2, fall: 0.8, drag: 0.1, radius: 0.012, hits: 'skirt' };
  const skirt = new Sway((name) => joints.get(name));
  skirt.add(body);
  const front = () => { // of the end of the strip
    body.updateWorldMatrix(true, true);
    skirt.step(1 / 30);
    return skirt.chains[0].tail.clone().applyMatrix4(strip.matrixWorld).z;
  };
  let end = 0;
  for (let i = 0; i < 60; i++) end = front();
  check(Math.abs(end - 0.2) < 0.005, 'her skirt hangs as it was made while her hands are elsewhere');
  hand.position.z = 0.18;
  let most = 0; // from one picture to the next
  for (let i = 0; i < 90; i++) {
    const was = end;
    end = front();
    most = Math.max(most, Math.abs(end - was));
  }
  check(end < 0.16, `her skirt lies under her hand (${((0.18 - end) * 100).toFixed(1)} cm behind the middle of it)`);
  check(most < 0.02 && Math.abs(front() - end) < 0.0005, 'and goes there softly, and lies still');
}

if (failures) process.exit(1);
