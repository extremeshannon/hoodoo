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

export async function artworkImage(url, headers, signal) {
  const response = await fetch(url, {headers, credentials: "same-origin", signal});
  if (!response.ok || !["image/png", "image/jpeg", "image/webp"].includes(response.headers.get("Content-Type"))) {
    throw new Error("Could not load that artwork image revision.");
  }
  return createImageBitmap(await response.blob());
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

  const artworkCanvas = document.createElement("canvas");
  artworkCanvas.width = artworkCanvas.height = 1024;
  const context = artworkCanvas.getContext("2d");
  const texture = new THREE.CanvasTexture(artworkCanvas);
  texture.flipY = false;
  texture.colorSpace = THREE.SRGBColorSpace;
  const overlays = new Map();
  const artworkZones = new Set(Object.values(model.artwork_regions || {}).map(region => region.zone));
  for (const zone of artworkZones) {
    overlays.set(model.zones[zone], new THREE.MeshBasicMaterial({
      map: texture, transparent: true, depthWrite: false, visible: false, polygonOffset: true,
      polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    }));
  }
  const meshes = [];
  gltf.scene.traverse(object => { if (object.isMesh) meshes.push(object); });
  const hidden = new THREE.MeshBasicMaterial({visible: false});
  const renderableZones = new Set();
  for (const mesh of meshes) {
    if (!mesh.geometry.getAttribute("uv")) continue;
    const source = [mesh.material].flat();
    if (!source.some(material => overlays.has(material.name))) continue;
    const layer = mesh.clone(false);
    layer.position.set(0, 0, 0);
    layer.quaternion.identity();
    layer.scale.set(1, 1, 1);
    layer.matrixAutoUpdate = true;
    const layers = source.map(material => {
      if (overlays.has(material.name)) renderableZones.add(material.name);
      return overlays.get(material.name) || hidden;
    });
    layer.material = Array.isArray(mesh.material) ? layers : layers[0];
    layer.renderOrder = 1;
    mesh.add(layer);
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({antialias: true, alpha: true});
  } catch (error) {
    dispose(gltf.scene);
    texture.dispose();
    hidden.dispose();
    overlays.forEach(material => material.dispose());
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
    const style = getComputedStyle(host);
    const padding = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
    const width = Math.max(Math.floor(host.clientWidth - padding), 1);
    const height = Math.min(Math.max(width * 0.67, 200), 510);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
    renderer.domElement.style.height = height + "px";
    render();
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.domElement.setAttribute("aria-label", "Interactive 3D product model");
  renderer.domElement.style.display = "block";
  renderer.domElement.style.width = "100%";
  host.replaceChildren(renderer.domElement);
  controls.addEventListener("change", render);
  view("Front");
  const observer = new ResizeObserver(resize);
  observer.observe(host);
  resize();

  function close() {
    if (pickDispose) pickDispose();
    observer.disconnect();
    controls.dispose();
    dispose(scene);
    texture.dispose();
    hidden.dispose();
    overlays.forEach(material => material.dispose());
    renderer.dispose();
    renderer.domElement.remove();
  }
  signal.addEventListener("abort", close, {once: true});
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let pickDispose = null;
  function enableMaterialPick(handler) {
    if (pickDispose) pickDispose();
    function onPointer(event) {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(meshes, false);
      if (!hits.length) return;
      const hit = hits[0].object;
      const mat = [hit.material].flat().find(item => item && item.name);
      if (!mat) return;
      handler({materialName: mat.name, meshName: hit.name || ""});
    }
    renderer.domElement.addEventListener("pointerdown", onPointer);
    pickDispose = () => renderer.domElement.removeEventListener("pointerdown", onPointer);
    return pickDispose;
  }
  return {
    view,
    enableMaterialPick,
    artwork(image, placement) {
      const region = placement && model.artwork_regions?.[placement.region];
      const material = region && model.zones[region.zone];
      context.clearRect(0, 0, 1024, 1024);
      overlays.forEach(overlay => { overlay.visible = false; });
      if (image && region) {
        if (!renderableZones.has(material)) throw new Error("This artwork region has no UV coordinates in the model.");
        const left = region.left * 1024;
        const top = region.top * 1024;
        const width = region.width * 1024;
        const height = region.height * 1024;
        const ratio = Math.min(width / image.width, height / image.height) * placement.scale;
        context.save();
        context.beginPath();
        context.rect(left, top, width, height);
        context.clip();
        context.translate(left + placement.x * width, top + placement.y * height);
        context.rotate((placement.rotation || 0) * Math.PI / 180);
        context.drawImage(image, -image.width * ratio / 2, -image.height * ratio / 2, image.width * ratio, image.height * ratio);
        context.restore();
        overlays.get(material).visible = true;
      }
      texture.needsUpdate = true;
      render();
    },
    color(zone, value) {
      materials.get(model.zones[zone])?.forEach(material => material.color.set(value));
      render();
    },
    initialColor(zone) {
      return "#" + [...materials.get(model.zones[zone])][0].color.getHexString();
    },
  };
}
