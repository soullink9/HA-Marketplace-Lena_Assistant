// Lena's clothes: each outfit is a small model of its own, made on the same joints as she is. Here it's put on her.

import { Skeleton } from './engine/three.min.js';

/** A joint's name as the model writes it; the engine leaves out the dots. */
export const nameOf = (part) => part.userData.name ?? part.name;

/**
 * The clothes keep their colors in their points, and with them how much each is metal or how much one sees of it
 * ("alpha" in the material's extras), so a dress full of gold thread and stones needs no pictures.
 */
export function finish(material) {
  material.forceSinglePass = true; // or what's see-through is drawn twice, first its back: at her size that doesn't show
  if (material.userData.glow) material.toneMapped = false; // her wings shine by themselves
  if (material.userData.alpha !== 'metal' && material.userData.alpha !== 'seen') return;
  const metal = material.userData.alpha === 'metal';
  material.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <roughnessmap_fragment>', metal ? 'float roughnessFactor = mix( 0.62, 0.3, vColor.a );' : 'float roughnessFactor = 0.5;')
      .replace('#include <metalnessmap_fragment>', `float metalnessFactor = ${metal ? 'vColor.a * 0.85' : '0.05'};`)
      .replace('#include <emissivemap_fragment>', 'totalEmissiveRadiance += diffuseColor.rgb * 0.22;');
  };
  material.customProgramCacheKey = () => material.userData.alpha;
}

/**
 * Puts the outfit [gltf] on her: its meshes follow the joints of her own that have the same names, and what hangs is
 * hung on them. [bones]: her joints by name. What it covers of her in every pose ("covers" in its extras, by "part") is
 * left out, so it can't show through where cloth and skin bend differently. Returns what [undress] needs.
 */
export function dress(gltf, model, bones, skin) {
  const parts = [];
  const hung = [];
  gltf.scene.updateMatrixWorld(true);
  const own = new Map();
  const covers = new Set();
  gltf.scene.traverse((part) => {
    if (part.isBone && part.userData.sway) own.set(nameOf(part), part);
    for (const name of part.userData.covers ?? []) covers.add(name);
  });
  for (const bone of own.values()) {
    if (bone.parent?.userData.sway) continue;
    const to = bones.get(nameOf(bone.parent));
    if (!to) throw new Error(`the outfit hangs on ${nameOf(bone.parent)}, which she doesn't have`);
    to.add(bone);
    hung.push(bone);
  }
  const meshes = [];
  gltf.scene.traverse((part) => { if (part.isSkinnedMesh) meshes.push(part); });
  for (const mesh of meshes) {
    const joints = mesh.skeleton.bones.map((bone) => own.get(nameOf(bone)) ?? bones.get(nameOf(bone)));
    if (joints.some((bone) => !bone)) throw new Error('the outfit was made for another model');
    if (mesh.material.name === 'skin' && skin) mesh.material = skin;
    else finish(mesh.material);
    const { bindMatrix } = mesh;
    model.add(mesh);
    mesh.bind(new Skeleton(joints, mesh.skeleton.boneInverses), bindMatrix);
    mesh.frustumCulled = false;
    parts.push(mesh);
  }
  const under = [];
  if (covers.size) model.traverse((part) => { if (covers.has(part.userData.part)) under.push(part); });
  for (const part of under) part.visible = false;
  return { parts, hung, under };
}

/** Takes it off again, and gives back the memory it took. */
export function undress({ parts, hung, under }, skin) {
  for (const part of under) part.visible = true;
  for (const bone of hung) bone.removeFromParent();
  for (const mesh of parts) {
    mesh.removeFromParent();
    mesh.skeleton.dispose();
    mesh.geometry.dispose();
    if (mesh.material !== skin) mesh.material.dispose();
  }
}
