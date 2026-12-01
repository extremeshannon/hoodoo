import * as THREE from "three";

var IN = 0.0254;

function clothMat(hex) {
  return new THREE.MeshStandardMaterial({
    color: new THREE.Color(hex || "#1a1a1a"),
    roughness: 0.78,
    metalness: 0.03,
    side: THREE.DoubleSide,
  });
}

function locMap(kind) {
  if (kind === "beanie") {
    return {
      front: { pos: [0, 0.08, 0.18], rot: [0, 0, 0], areaW: 2.75, areaH: 2.5 },
      cuff: { pos: [0, -0.12, 0.19], rot: [0, 0, 0], areaW: 4.5, areaH: 2.0 },
      back: { pos: [0, 0.08, -0.18], rot: [0, Math.PI, 0], areaW: 3.5, areaH: 2.25 },
    };
  }
  if (kind === "bucket") {
    return {
      front: { pos: [0, 0.06, 0.18], rot: [0, 0, 0], areaW: 2.75, areaH: 2.5 },
      back: { pos: [0, 0.06, -0.18], rot: [0, Math.PI, 0], areaW: 3.5, areaH: 2.25 },
    };
  }
  return {
    front: { pos: [0, 0.06, 0.175], rot: [-0.08, 0, 0], areaW: 2.75, areaH: 2.5 },
    back: { pos: [0, 0.04, -0.17], rot: [0, Math.PI, 0], areaW: 3.5, areaH: 2.25 },
    left_side: { pos: [-0.17, 0.04, 0.05], rot: [0, -1.15, 0], areaW: 2.25, areaH: 2.0 },
    right_side: { pos: [0.17, 0.04, 0.05], rot: [0, 1.15, 0], areaW: 2.25, areaH: 2.0 },
  };
}

function buildBallcap(mat, rib) {
  var g = new THREE.Group();
  var crown = new THREE.Mesh(new THREE.SphereGeometry(0.18, 28, 18, 0, Math.PI * 2, 0, Math.PI * 0.52), mat);
  crown.position.y = 0.02;
  crown.scale.set(1.08, 0.95, 1.05);
  g.add(crown);
  var band = new THREE.Mesh(new THREE.CylinderGeometry(0.185, 0.19, 0.045, 28, 1, true), rib);
  band.position.y = -0.01;
  g.add(band);
  var brim = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.16, 0.018, 22, 1, false, -1.05, 2.1), mat);
  brim.scale.set(1.15, 1, 1.55);
  brim.rotation.x = 0.12;
  brim.position.set(0, -0.035, 0.13);
  g.add(brim);
  var button = new THREE.Mesh(new THREE.SphereGeometry(0.018, 12, 10), rib);
  button.position.y = 0.185;
  g.add(button);
  return g;
}

function buildBeanie(mat, rib) {
  var g = new THREE.Group();
  var body = new THREE.Mesh(new THREE.SphereGeometry(0.17, 28, 18, 0, Math.PI * 2, 0, Math.PI * 0.72), mat);
  body.scale.set(1.05, 1.2, 1.05);
  body.position.y = 0.04;
  g.add(body);
  var cuff = new THREE.Mesh(new THREE.CylinderGeometry(0.185, 0.19, 0.08, 28), rib);
  cuff.position.y = -0.12;
  g.add(cuff);
  return g;
}

function buildBucket(mat, rib) {
  var g = new THREE.Group();
  var crown = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.19, 0.16, 28), mat);
  crown.position.y = 0.05;
  g.add(crown);
  var brim = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.22, 0.02, 28), rib);
  brim.position.y = -0.03;
  g.add(brim);
  return g;
}

function buildHat(kind, hex) {
  var mat = clothMat(hex);
  var rib = clothMat(hex);
  rib.color.offsetHSL(0, 0, -0.08);
  if (kind === "beanie") return buildBeanie(mat, rib);
  if (kind === "bucket") return buildBucket(mat, rib);
  return buildBallcap(mat, rib);
}

function dummyFromSpec(spec) {
  var dummy = new THREE.Object3D();
  dummy.rotation.set(spec.rot[0], spec.rot[1], spec.rot[2] || 0);
  dummy.updateMatrix();
  return dummy;
}

function frameFromItem(item, kind) {
  var spec = locMap(kind)[item.location] || locMap(kind).front;
  if (!spec) return null;
  var dummy = dummyFromSpec(spec);
  var nx = (item.xIn || spec.areaW / 2) / spec.areaW - 0.5;
  var ny = 0.5 - (item.yIn || spec.areaH / 2) / spec.areaH;
  var local = new THREE.Vector3(nx * spec.areaW * IN, ny * spec.areaH * IN, 0.004);
  local.applyQuaternion(dummy.quaternion);
  var pos = new THREE.Vector3(spec.pos[0], spec.pos[1], spec.pos[2]).add(local);
  return {
    spec: spec,
    dummy: dummy,
    pos: pos,
    w: Math.max(0.02, (item.wIn || 2) * IN),
    h: Math.max(0.02, (item.hIn || 2) * IN),
  };
}

export function mountEmbroidery3D(canvas) {
  var scene = new THREE.Scene();
  scene.background = new THREE.Color(0x12151a);
  scene.add(new THREE.AmbientLight(0xffffff, 0.4));
  scene.add(new THREE.HemisphereLight(0xf2f6fa, 0x2a3340, 0.8));
  var key = new THREE.DirectionalLight(0xffffff, 1.5);
  key.position.set(1.4, 2.2, 2.4);
  scene.add(key);
  var fill = new THREE.DirectionalLight(0xdce8f2, 0.4);
  fill.position.set(-2.0, 0.6, 1.2);
  scene.add(fill);
  var rim = new THREE.DirectionalLight(0x36b4e5, 0.28);
  rim.position.set(-0.6, 1.4, -1.8);
  scene.add(rim);

  var stage = new THREE.Group();
  scene.add(stage);
  var hat = new THREE.Group();
  stage.add(hat);
  var decals = new THREE.Group();
  stage.add(decals);

  var cam = new THREE.PerspectiveCamera(30, 1, 0.05, 40);
  cam.position.set(0.28, 0.18, 0.85);
  cam.lookAt(0, 0.04, 0);
  var renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: false });
  canvas.style.cursor = "grab";
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setClearColor(0x12151a, 1);

  var raycaster = new THREE.Raycaster();
  var pointerNdc = new THREE.Vector2();
  var interactCb = null;
  var selectedId = null;
  var orbiting = false;
  var lastX = 0;
  var rotY = 0.25;
  var drag3d = null;
  var locHit = [];
  var helperGroups = [];
  var pending = [];
  stage.rotation.y = rotY;

  var kind = "ballcap";
  var hex = "#1a1a1a";
  var running = true;

  function emit(ev) {
    if (interactCb) interactCb(ev);
  }

  function setNdc(e) {
    var r = canvas.getBoundingClientRect();
    pointerNdc.x = ((e.clientX - r.left) / Math.max(r.width, 1)) * 2 - 1;
    pointerNdc.y = -((e.clientY - r.top) / Math.max(r.height, 1)) * 2 + 1;
  }

  function locWorldPlane(location) {
    var spec = locMap(kind)[location] || locMap(kind).front;
    if (!spec) return null;
    var dummy = dummyFromSpec(spec);
    stage.updateMatrixWorld(true);
    var origin = new THREE.Vector3(spec.pos[0], spec.pos[1], spec.pos[2]);
    stage.localToWorld(origin);
    var q = new THREE.Quaternion();
    stage.getWorldQuaternion(q);
    q.multiply(dummy.quaternion);
    var normal = new THREE.Vector3(0, 0, 1).applyQuaternion(q);
    return new THREE.Plane().setFromNormalAndCoplanarPoint(normal, origin);
  }

  function hitToInches(location, worldPoint) {
    var spec = locMap(kind)[location] || locMap(kind).front;
    if (!spec) return null;
    var dummy = dummyFromSpec(spec);
    var local = worldPoint.clone();
    stage.worldToLocal(local);
    var rel = local.sub(new THREE.Vector3(spec.pos[0], spec.pos[1], spec.pos[2]));
    rel.applyQuaternion(dummy.quaternion.clone().invert());
    return {
      xIn: rel.x / IN + spec.areaW / 2,
      yIn: spec.areaH / 2 - rel.y / IN,
    };
  }

  function positionHandles(group, w, h) {
    var hw = w / 2;
    var hh = h / 2;
    var map = { tl: [-hw, hh], tr: [hw, hh], bl: [-hw, -hh], br: [hw, -hh] };
    group.children.forEach(function (ch) {
      if (!ch.userData || ch.userData.kind !== "handle") return;
      var xy = map[ch.userData.corner];
      if (xy) ch.position.set(xy[0], xy[1], 0.004);
    });
  }

  function showHandles(id) {
    selectedId = id || null;
    helperGroups.forEach(function (g) {
      var on = g.userData.id === selectedId;
      g.children.forEach(function (ch) {
        if (ch.userData && (ch.userData.kind === "handle" || ch.userData.kind === "outline")) ch.visible = on;
      });
    });
  }

  function resize() {
    var frame = canvas.parentElement || canvas;
    var w = Math.max(1, frame.clientWidth || 1);
    var h = Math.max(1, frame.clientHeight || 1);
    renderer.setSize(w, h, false);
    cam.aspect = w / h;
    cam.updateProjectionMatrix();
  }

  function disposeObj(obj, dropMaps) {
    obj.traverse(function (ch) {
      if (ch.geometry) ch.geometry.dispose();
      var mats = ch.material ? (Array.isArray(ch.material) ? ch.material : [ch.material]) : [];
      mats.forEach(function (m) {
        if (!m) return;
        if (dropMaps && m.map && m.map.dispose) m.map.dispose();
        if (m.dispose) m.dispose();
      });
    });
  }

  function rebuild() {
    while (hat.children.length) {
      var ch = hat.children[0];
      hat.remove(ch);
      disposeObj(ch, false);
    }
    hat.add(buildHat(kind, hex));
  }

  function setGarment(nextKind, nextHex) {
    var k = nextKind || "ballcap";
    var h = nextHex || "#1a1a1a";
    if (k === kind && h === hex && hat.children.length) return;
    kind = k;
    hex = h;
    rebuild();
    paintDecals(pending);
  }

  function clearDecals() {
    while (decals.children.length) {
      var d = decals.children[0];
      decals.remove(d);
      disposeObj(d, true);
    }
    helperGroups = [];
    locHit = [];
  }

  function rebuildLocHits() {
    locHit = [];
    var map = locMap(kind);
    Object.keys(map).forEach(function (id) {
      var spec = map[id];
      var dummy = dummyFromSpec(spec);
      var mesh = new THREE.Mesh(
        new THREE.PlaneGeometry(Math.max(0.04, spec.areaW * IN), Math.max(0.04, spec.areaH * IN)),
        new THREE.MeshBasicMaterial({ visible: false, side: THREE.DoubleSide, depthWrite: false })
      );
      mesh.position.set(spec.pos[0], spec.pos[1], spec.pos[2]);
      mesh.quaternion.copy(dummy.quaternion);
      mesh.userData.location = id;
      decals.add(mesh);
      locHit.push(mesh);
    });
  }

  function paintDecals(items) {
    clearDecals();
    pending = items || [];
    rebuildLocHits();
    pending.forEach(function (item) {
      var frame = frameFromItem(item, kind);
      if (!frame || !item.image) return;
      var tex = new THREE.CanvasTexture(item.image);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.needsUpdate = true;
      var mat = new THREE.MeshBasicMaterial({
        map: tex,
        transparent: true,
        depthWrite: false,
        side: THREE.DoubleSide,
        polygonOffset: true,
        polygonOffsetFactor: -1,
      });
      var group = new THREE.Group();
      group.position.copy(frame.pos);
      group.quaternion.copy(frame.dummy.quaternion);
      group.userData.id = item.id;
      group.userData.location = item.location;
      var mesh = new THREE.Mesh(new THREE.PlaneGeometry(frame.w, frame.h), mat);
      mesh.renderOrder = 2;
      mesh.userData.kind = "art";
      mesh.userData.id = item.id;
      mesh.userData.location = item.location;
      group.add(mesh);
      var hit = new THREE.Mesh(
        new THREE.PlaneGeometry(frame.w, frame.h),
        new THREE.MeshBasicMaterial({ visible: false, side: THREE.DoubleSide, depthWrite: false })
      );
      hit.userData.kind = "hit";
      hit.userData.id = item.id;
      hit.userData.location = item.location;
      group.add(hit);
      var outline = new THREE.LineLoop(
        new THREE.BufferGeometry().setFromPoints([
          new THREE.Vector3(-frame.w / 2, -frame.h / 2, 0.003),
          new THREE.Vector3(frame.w / 2, -frame.h / 2, 0.003),
          new THREE.Vector3(frame.w / 2, frame.h / 2, 0.003),
          new THREE.Vector3(-frame.w / 2, frame.h / 2, 0.003),
        ]),
        new THREE.LineBasicMaterial({ color: 0x36b4e5, depthTest: false })
      );
      outline.renderOrder = 9;
      outline.userData.kind = "outline";
      outline.visible = item.id === selectedId;
      group.add(outline);
      ["tl", "tr", "bl", "br"].forEach(function (corner) {
        var handle = new THREE.Mesh(
          new THREE.SphereGeometry(0.01, 14, 12),
          new THREE.MeshBasicMaterial({ color: 0x36b4e5, depthTest: false })
        );
        handle.renderOrder = 10;
        handle.userData.kind = "handle";
        handle.userData.corner = corner;
        handle.userData.id = item.id;
        handle.userData.location = item.location;
        handle.visible = item.id === selectedId;
        group.add(handle);
      });
      positionHandles(group, frame.w, frame.h);
      decals.add(group);
      helperGroups.push(group);
    });
  }

  function setDecals(items) {
    pending = items || [];
    paintDecals(pending);
    showHandles(selectedId);
  }

  function nudge(item) {
    if (!item) return;
    pending.forEach(function (p) {
      if (p.id !== item.id) return;
      p.xIn = item.xIn;
      p.yIn = item.yIn;
      p.wIn = item.wIn;
      p.hIn = item.hIn;
      p.location = item.location;
    });
    var frame = frameFromItem(item, kind);
    if (!frame) return;
    helperGroups.forEach(function (g) {
      if (g.userData.id !== item.id) return;
      g.position.copy(frame.pos);
      g.quaternion.copy(frame.dummy.quaternion);
      g.children.forEach(function (ch) {
        if (ch.userData && (ch.userData.kind === "hit" || ch.userData.kind === "art")) {
          ch.geometry.dispose();
          ch.geometry = new THREE.PlaneGeometry(frame.w, frame.h);
        }
        if (ch.userData && ch.userData.kind === "outline") {
          ch.geometry.dispose();
          ch.geometry = new THREE.BufferGeometry().setFromPoints([
            new THREE.Vector3(-frame.w / 2, -frame.h / 2, 0.003),
            new THREE.Vector3(frame.w / 2, -frame.h / 2, 0.003),
            new THREE.Vector3(frame.w / 2, frame.h / 2, 0.003),
            new THREE.Vector3(-frame.w / 2, frame.h / 2, 0.003),
          ]);
        }
      });
      positionHandles(g, frame.w, frame.h);
    });
  }

  function pickInteract(e) {
    setNdc(e);
    raycaster.setFromCamera(pointerNdc, cam);
    var handles = [];
    var hits = [];
    helperGroups.forEach(function (g) {
      g.children.forEach(function (ch) {
        if (ch.userData && ch.userData.kind === "handle" && ch.visible) handles.push(ch);
        if (ch.userData && ch.userData.kind === "hit") hits.push(ch);
      });
    });
    var h = raycaster.intersectObjects(handles, false)[0];
    if (h) return { type: "handle", obj: h.object, point: h.point };
    h = raycaster.intersectObjects(hits, false)[0];
    if (h) return { type: "hit", obj: h.object, point: h.point };
    return null;
  }

  canvas.addEventListener("pointerdown", function (e) {
    var hit = pickInteract(e);
    if (hit) {
      var id = hit.obj.userData.id;
      var location = hit.obj.userData.location;
      var item = pending.find(function (p) { return p.id === id; });
      emit({ type: "select", id: id, location: location });
      showHandles(id);
      var inches = hitToInches(location, hit.point);
      drag3d = {
        type: hit.type === "handle" ? "resize" : "move",
        id: id,
        location: location,
        grabX: inches ? inches.xIn : 0,
        grabY: inches ? inches.yIn : 0,
        xIn: item ? item.xIn : 0,
        yIn: item ? item.yIn : 0,
        wIn: item ? item.wIn : 2,
        hIn: item ? item.hIn : 2,
      };
    canvas.setPointerCapture(e.pointerId);
    canvas.style.cursor = hit.type === "handle" ? "nwse-resize" : "grabbing";
    e.preventDefault();
    return;
    }
    orbiting = true;
    lastX = e.clientX;
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener("pointermove", function (e) {
    if (drag3d) {
      var plane = locWorldPlane(drag3d.location);
      if (!plane) return;
      setNdc(e);
      raycaster.setFromCamera(pointerNdc, cam);
      var pt = new THREE.Vector3();
      if (!raycaster.ray.intersectPlane(plane, pt)) return;
      var inches = hitToInches(drag3d.location, pt);
      if (!inches) return;
      if (drag3d.type === "move") {
        emit({
          type: "move",
          id: drag3d.id,
          location: drag3d.location,
          xIn: drag3d.xIn + (inches.xIn - drag3d.grabX),
          yIn: drag3d.yIn + (inches.yIn - drag3d.grabY),
        });
      } else {
        var aspect = drag3d.wIn / Math.max(drag3d.hIn, 0.05);
        var candW = Math.abs(inches.xIn - drag3d.xIn) * 2;
        var candH = Math.abs(inches.yIn - drag3d.yIn) * 2;
        var nw;
        var nh;
        if (candW / aspect >= candH) {
          nw = Math.max(0.5, candW);
          nh = nw / aspect;
        } else {
          nh = Math.max(0.5, candH);
          nw = nh * aspect;
        }
        emit({
          type: "resize",
          id: drag3d.id,
          location: drag3d.location,
          wIn: nw,
          hIn: nh,
          xIn: drag3d.xIn,
          yIn: drag3d.yIn,
        });
      }
      e.preventDefault();
      return;
    }
    if (orbiting) {
      rotY += (e.clientX - lastX) * 0.01;
      lastX = e.clientX;
      stage.rotation.y = rotY;
      return;
    }
    var over = pickInteract(e);
    canvas.style.cursor = over ? (over.type === "handle" ? "nwse-resize" : "grab") : "grab";
  });
  function endPointer() {
    if (drag3d) {
      emit({ type: "end", id: drag3d.id });
      drag3d = null;
    }
    orbiting = false;
    canvas.style.cursor = "grab";
  }
  canvas.addEventListener("pointerup", endPointer);
  canvas.addEventListener("pointercancel", endPointer);

  function tick() {
    if (!running) return;
    requestAnimationFrame(tick);
    renderer.render(scene, cam);
  }

  rebuild();
  resize();
  tick();
  window.addEventListener("resize", resize);
  var ro = null;
  if (typeof ResizeObserver !== "undefined") {
    ro = new ResizeObserver(resize);
    ro.observe(canvas.parentElement || canvas);
  }

  return {
    setGarment: setGarment,
    setDecals: setDecals,
    setSelected: showHandles,
    nudge: nudge,
    onInteract: function (fn) { interactCb = fn; },
    hitLocation: function (cx, cy) {
      var r = canvas.getBoundingClientRect();
      pointerNdc.x = ((cx - r.left) / Math.max(r.width, 1)) * 2 - 1;
      pointerNdc.y = -((cy - r.top) / Math.max(r.height, 1)) * 2 + 1;
      raycaster.setFromCamera(pointerNdc, cam);
      var hit = raycaster.intersectObjects(locHit, false)[0];
      return hit && hit.object.userData.location ? hit.object.userData.location : null;
    },
    resize: resize,
    dispose: function () {
      running = false;
      window.removeEventListener("resize", resize);
      if (ro) ro.disconnect();
      clearDecals();
      renderer.dispose();
    },
  };
}
