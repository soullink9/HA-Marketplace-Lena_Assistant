// Checks which expressions go with how she feels and which motion comes next (assets/figure/figure.js and faces.json), and
// that she gives way on a slow display. Run by run.sh, in Node.
import { readFileSync } from 'node:fs';
import { AnimationMixer, GLTFLoader, WebGLRenderer } from './figure/engine/three.min.js';
import { ANIMATIONS, Figure, faceFor, lookFor, plain } from './figure/figure.js';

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

const faces = Object.keys(map.faces);
const used = ['moods', 'energy', 'moments'].flatMap((kind) => Object.values(map[kind]));
used.push(...Object.values(map.looks));
check(used.every((face) => Object.entries(face).every(([name, amount]) => faces.includes(name) && amount > 0 && amount <= 1)), 'every feeling uses expressions a model can have');

check(same(lookFor('Surprised', map, (name) => name === 'Surprised'), { Surprised: 1 }) && lookFor('Surprised', map, none).Curious === 1, 'a look that comes with her words, too');
check(map.smiling.every((name) => name in map.faces || name in map.moods || name in map.moments), 'she smiles while talking for feelings she has');

// What she does next, with a model that has every motion: only their names and lengths matter here.
const her = Object.assign(Object.create(Figure.prototype), {
  map, time: 0, state: { doing: 'idle', feelings: null, sits: false }, faces: new Map(), once: null, worn: null, tried: null,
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

// Drawn on a display that takes [each] ms for a picture, for a minute.
const display = (each) => {
  const drawn = Object.assign(Object.create(Figure.prototype), { late: 0, rest: 0, sharpness: 1 });
  for (let time = 0; time < 60_000; time += Math.max(each, 50, drawn.rest)) drawn.keepUp(Math.max(each, 50, drawn.rest), Math.max(50, drawn.rest));
  return drawn;
};
const [quick, slow] = [display(20), display(300)];
check(quick.sharpness === 1 && quick.rest === 0, 'a display that keeps up draws her sharp and smooth');
check(slow.sharpness === 0.5 && slow.rest === 250, 'a slow one draws her less sharp, then less often, so the dashboard gets its turn');

if (failures) process.exit(1);
