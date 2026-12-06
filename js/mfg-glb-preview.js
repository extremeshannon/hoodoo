import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const directions = {
  Front: [0, 0.25, 1], Back: [0, 0.25, -1], Left: [-1, 0.25, 0],
  Right: [1, 0.25, 0], Detail: [0.65, 0.5, 0.9],
};

function dispose(scene) {
  const resources = new Set();
  scene.traverse(object => {
    if (object.geometry) resources.add(object.geometry);
    const materials = object.material ? [object.material].flat() : [];
    materials.forEach(material => {
      resources.add(material);
      Object.values(material).filter(value => value?.isTexture).forEach(texture => resources.add(texture));
    });
  });
  resources.forEach(resource => resource.dispose());
}

export async function modelPreview(host, url, model, headers, signal) {
  const response = await fetch(url, {headers, credentials: "same-origin", signal});
  if (!response.ok) throw new Error("The model revision could not be downloaded.");
  const buffer = await response.arrayBuffer();
  const manager = new THREE.LoadingManager();
  manager.setURLModifier(uri => {
    if (!uri.startsWith("blob:") && !uri.startsWith("data:")) {
      throw new Error("The GLB must contain all model resources.");
    }
    return uri;
  });
  const gltf = await new GLTFLoader(manager).parseAsync(buffer, "");
  if (signal.aborted || !host.isConnected) {
    dispose(gltf.scene);
    return null;
  }
  const materials = new Map();
  gltf.scene.traverse(object => {
    if (!object.isMesh) return;
    [object.material].flat().forEach(material => {
      if (!materials.has(material.name)) materials.set(material.name, new Set());
      materials.get(material.name).add(material);
    });
  });
  for (const material of Object.values(model.zones)) {
    const mapped = materials.get(material);
    if (!mapped || [...mapped].some(item => !item.color)) {
      dispose(gltf.scene);
      throw new Error("The GLB is missing the color material " + material + ".");
    }
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({antialias: true, alpha: true});
  } catch (error) {
    dispose(gltf.scene);
    throw error;
  }
  const scene = new THREE.Scene();
  scene.add(gltf.scene, new THREE.HemisphereLight(0xffffff, 0x777777, 2));
  const light = new THREE.DirectionalLight(0xffffff, 2);
  light.position.set(3, 4, 5);
  scene.add(light);
  const bounds = new THREE.Box3().setFromObject(gltf.scene);
  const center = bounds.getCenter(new THREE.Vector3());
  const span = Math.max(bounds.getSize(new THREE.Vector3()).length(), 0.01);
  const camera = new THREE.PerspectiveCamera(35, 1, span / 100, span * 50);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.copy(center);
  controls.minDistance = span / 4;
  controls.maxDistance = span * 10;

  function render() {
    renderer.render(scene, camera);
  }
  function view(name) {
    const direction = directions[name];
    if (!direction) return;
    camera.position.copy(center).addScaledVector(new THREE.Vector3(...direction).normalize(), span * (name === "Detail" ? 1.15 : 1.75));
    controls.update();
    render();
  }
  function resize() {
    const width = Math.max(host.clientWidth, 140);
    const height = Math.min(Math.max(width * 0.67, 200), 510);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height);
    render();
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.domElement.setAttribute("aria-label", "Interactive 3D product model");
  host.replaceChildren(renderer.domElement);
  controls.addEventListener("change", render);
  view("Front");
  const observer = new ResizeObserver(resize);
  observer.observe(host);
  resize();

  function close() {
    observer.disconnect();
    controls.dispose();
    dispose(scene);
    renderer.dispose();
    renderer.domElement.remove();
  }
  signal.addEventListener("abort", close, {once: true});
  return {
    view,
    color(zone, value) {
      materials.get(model.zones[zone])?.forEach(material => material.color.set(value));
      render();
    },
    initialColor(zone) {
      return "#" + [...materials.get(model.zones[zone])][0].color.getHexString();
    },
  };
}
