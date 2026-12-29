// Lena's face where she's drawn with few dots. On a TV her head is a dozen of them across, and each of her eyes less than
// two: with the skin around them they average out to one blurred band. So there she wears makeup, as people on a stage do
// for the last row: dark lashes around her eyes, darker irises, redder lips, and less blush. Close up it would be too much.

import { Vector3 } from './engine/three.min.js';

const EYE = [0.012, 0.018]; // how far her lashes reach from the middle of an eye, at least and at most, as a part of her picture's height
const DOTS = 1.2; // or this many of the screen's dots, in between
const IRIS = 0.2; // how much of their light her eyes keep
const LASH = 0.1; // and the skin at her lashes
const PALE = 0.45; // how much of its color the rest of her face loses, for the blush
const FULL = 160; // a picture this many dots tall or less gets all of it,
const HALF = 330; // and one with this many half of it, which is enough for eyes that show by themselves
const SHUT = 0.45; // how much of the makeup on her eyes is left when they're shut

/** The middle of [mesh] as she stands now, in the world. */
function middle(mesh) {
  const at = new Vector3();
  const one = new Vector3();
  const points = mesh.geometry.attributes.position;
  const step = Math.max(1, Math.floor(points.count / 100));
  let count = 0;
  for (let i = 0; i < points.count; i += step, count++) at.add(mesh.getVertexPosition(i, one).applyMatrix4(mesh.matrixWorld));
  return at.divideScalar(count);
}

export class Makeup {
  /**
   * For [model], whose [head] is a bone. It takes a face of its own (skin with expressions), two eyes (materials whose
   * names begin with "eye") and teeth, which tell where her mouth is; a model without them goes without makeup.
   */
  constructor(model, head) {
    const parts = { eyes: [], teeth: [] };
    model.updateMatrixWorld(true);
    model.traverse((part) => {
      if (!part.isMesh) return;
      if (/^eye/i.test(part.material.name)) parts.eyes.push(part);
      if (/^teeth/i.test(part.material.name)) parts.teeth.push(part);
      if (part.material.name === 'skin' && Object.keys(part.morphTargetDictionary ?? {}).length > 1) this.face = part;
    });
    this.can = Boolean(head && this.face && parts.eyes.length === 2 && parts.teeth.length);
    if (!this.can) return;
    this.head = head;
    this.spots = [...parts.eyes, parts.teeth[0]].map((part) => head.worldToLocal(middle(part)));
    this.now = { left: { value: new Vector3() }, right: { value: new Vector3() }, mouth: { value: new Vector3() }, near: { value: 0 }, lash: { value: 1 }, much: { value: 1 } };
    this.bare = [this.face, ...parts.eyes].map((part) => [part, part.material]);
    this.made = this.bare.map(([part, material]) => {
      const other = material.clone();
      if (part === this.face) this.paint(other);
      return [part, other];
    });
  }

  paint(skin) {
    skin.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, this.now);
      shader.fragmentShader = `uniform vec3 left, right, mouth;\nuniform float near, lash, much;\n${shader.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
        {
          vec3 at = -vViewPosition;
          float eye = min(length((at - left) * vec3(0.85, 1.2, 0.5)), length((at - right) * vec3(0.85, 1.2, 0.5)));
          float lips = 1.0 - smoothstep(0.7, 1.1, length((at - mouth) * vec3(0.9, 1.7, 0.4)) / near);
          float grey = dot(diffuseColor.rgb, vec3(0.3, 0.6, 0.1));
          vec3 plain = mix(diffuseColor.rgb, grey * vec3(1.12, 0.97, 0.9), ${PALE} * much);
          diffuseColor.rgb = mix(plain, diffuseColor.rgb * vec3(0.85, 0.5, 0.52), lips * much) * mix(1.0, lash, 1.0 - smoothstep(0.55, 1.0, eye / near));
        }`)}`;
    };
    skin.customProgramCacheKey = () => 'makeup';
  }

  /** Puts it on, for a picture that's [dots] of the screen's tall, or takes it off (null). */
  wear(dots) {
    if (!this.can) return;
    for (const [part, material] of dots ? this.made : this.bare) part.material = material;
    this.on = Boolean(dots);
    if (!dots) return;
    this.dots = dots;
    const much = 1 - 0.5 * Math.min(1, Math.max(0, (dots - FULL) / (HALF - FULL)));
    this.now.much.value = much;
    // Her face comes first in both; the rest are her eyes.
    this.made.slice(1).forEach(([, eye], i) => eye.color.copy(this.bare[i + 1][1].color).multiplyScalar(1 - (1 - IRIS) * much));
  }

  /** Before each picture: where her eyes and her mouth are for [camera], and how far her eyes are [shut], 0 to 1. */
  update(camera, shut) {
    if (!this.on) return;
    camera.updateMatrixWorld();
    this.head.updateWorldMatrix(true, false);
    const { left, right, mouth, near, lash } = this.now;
    [left, right, mouth].forEach(({ value }, i) => value.copy(this.spots[i]).applyMatrix4(this.head.matrixWorld).applyMatrix4(camera.matrixWorldInverse));
    const dot = (2 * -mouth.value.z * Math.tan((camera.fov * Math.PI) / 360)) / this.dots;
    near.value = Math.min(EYE[1], Math.max(EYE[0], DOTS * dot));
    lash.value = 1 - (1 - LASH) * this.now.much.value * (1 - (1 - SHUT) * Math.min(1, shut));
  }
}
