// Checks which expressions go with how she feels (assets/figure/figure.js and faces.json), and that she gives
// way on a slow display. Run by run.sh, in Node.
import { readFileSync } from 'node:fs';
import { AnimationMixer, GLTFLoader, WebGLRenderer } from './figure/engine/three.min.js';
import { Figure, faceFor, plain } from './figure/figure.js';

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
check(used.every((face) => Object.entries(face).every(([name, amount]) => faces.includes(name) && amount > 0 && amount <= 1)), 'every feeling uses expressions a model can have');

// Drawn on a display that takes [each] ms for a picture, for a minute.
const display = (each) => {
  const her = Object.assign(Object.create(Figure.prototype), { late: 0, rest: 0, sharpness: 1 });
  for (let time = 0; time < 60_000; time += Math.max(each, 50, her.rest)) her.keepUp(Math.max(each, 50, her.rest), Math.max(50, her.rest));
  return her;
};
const [quick, slow] = [display(20), display(300)];
check(quick.sharpness === 1 && quick.rest === 0, 'a display that keeps up draws her sharp and smooth');
check(slow.sharpness === 0.5 && slow.rest === 250, 'a slow one draws her less sharp, then less often, so the dashboard gets its turn');

if (failures) process.exit(1);
