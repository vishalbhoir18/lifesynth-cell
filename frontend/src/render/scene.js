// Renderer, camera, lights and the dish environment (glass, chemical/light fields).
// Mapping: simulation (x, y) -> three.js (x, 0, -y); heading theta -> rotation.y = theta.
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

export function toScene(x, y, out = new THREE.Vector3()) {
  return out.set(x, 0, -y);
}

export class Stage {
  constructor(canvas) {
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.setSize(window.innerWidth, window.innerHeight);
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x02070c);
    this.scene.fog = new THREE.FogExp2(0x02070c, 0.0016);

    this.camera = new THREE.PerspectiveCamera(45, window.innerWidth / window.innerHeight, 0.5, 4000);
    this.camera.position.set(0, 230, 210);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.maxPolarAngle = Math.PI * 0.47;
    this.controls.minDistance = 6;
    this.controls.maxDistance = 900;
    this.controls.screenSpacePanning = false;

    this.hemi = new THREE.HemisphereLight(0x9fd8ff, 0x0a1620, 0.9);
    this.sun = new THREE.DirectionalLight(0xfff1d6, 1.6);
    this.sun.position.set(120, 260, 80);
    this.rim = new THREE.DirectionalLight(0x4fd1c5, 0.5);
    this.rim.position.set(-200, 80, -160);
    this.scene.add(this.hemi, this.sun, this.rim);

    this.world = new THREE.Group(); // ecosystem content
    this.scene.add(this.world);
    this.uniforms = { uTime: { value: 0 } };
    window.addEventListener("resize", () => this.resize());
  }

  resize() {
    this.camera.aspect = window.innerWidth / window.innerHeight;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(window.innerWidth, window.innerHeight);
  }

  setDaylight(dayFactor) {
    const d = THREE.MathUtils.clamp(dayFactor, 0, 1);
    this.sun.intensity = 0.25 + 1.75 * d;
    this.hemi.intensity = 0.45 + 0.6 * d;
    this.sun.color.setHSL(0.11, 0.6, 0.55 + 0.35 * d);
    this.scene.background.setRGB(0.008 + 0.01 * d, 0.02 + 0.025 * d, 0.035 + 0.03 * d);
    this.scene.fog.color.copy(this.scene.background);
  }

  topView(radius) {
    this.controls.target.set(0, 0, 0);
    this.camera.position.set(0, radius * 2.6, 0.01);
  }

  render(dt) {
    this.uniforms.uTime.value += dt;
    this.controls.update();
    this.renderer.render(this.scene, this.camera);
  }
}

// The dish floor: dissolved nutrients (teal), light (warm caustics) and pheromones (magenta),
// drawn from low-resolution data textures streamed by the server.
export class Dish {
  constructor(stage, models) {
    this.stage = stage;
    this.radius = 150;
    this.grid = 0;
    this.group = new THREE.Group();
    stage.world.add(this.group);
    this.textures = {};
    this.uniforms = {
      uNutrients: { value: null },
      uLight: { value: null },
      uPheromone: { value: null },
      uShow: { value: new THREE.Vector3(1, 1, 0) },
      uTime: stage.uniforms.uTime,
    };
    this.floor = new THREE.Mesh(
      new THREE.CircleGeometry(1, 160).rotateX(-Math.PI / 2),
      new THREE.ShaderMaterial({
        uniforms: this.uniforms,
        transparent: false,
        vertexShader: /* glsl */ `
          varying vec2 vUv;
          void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
        fragmentShader: /* glsl */ `
          uniform sampler2D uNutrients; uniform sampler2D uLight; uniform sampler2D uPheromone;
          uniform vec3 uShow; uniform float uTime;
          varying vec2 vUv;
          float caustic(vec2 p) {
            float v = 0.0;
            v += sin(p.x * 23.0 + uTime * 0.7 + sin(p.y * 17.0 + uTime * 0.5));
            v += sin(p.y * 29.0 - uTime * 0.6 + sin(p.x * 13.0 - uTime * 0.4));
            return 0.5 + 0.25 * v;
          }
          void main() {
            float n = texture2D(uNutrients, vUv).r;
            float l = texture2D(uLight, vUv).r;
            float p = texture2D(uPheromone, vUv).r;
            float r = length(vUv - 0.5) * 2.0;
            vec3 base = vec3(0.012, 0.045, 0.065);
            vec3 col = base;
            col += uShow.x * vec3(0.02, 0.22, 0.26) * pow(n, 1.2);
            col += uShow.y * vec3(0.32, 0.27, 0.13) * l * (0.75 + 0.5 * caustic(vUv * 3.0));
            col += uShow.z * vec3(0.55, 0.12, 0.45) * p;
            col *= smoothstep(1.02, 0.94, r);
            gl_FragColor = vec4(col, 1.0);
            #include <tonemapping_fragment>
            #include <colorspace_fragment>
          }`,
      }),
    );
    this.floor.position.y = -1.35;
    this.group.add(this.floor);
    const dish = models.petri_dish;
    if (dish?.glass) {
      const glass = new THREE.Mesh(
        dish.glass,
        new THREE.MeshPhysicalMaterial({
          color: 0xcfe8ff, roughness: 0.05, metalness: 0, transparent: true, opacity: 0.35, clearcoat: 1,
          emissive: 0x0a3040, emissiveIntensity: 0.6,
        }),
      );
      glass.rotation.x = 0; // glTF is already y-up
      this.glass = glass;
      this.group.add(glass);
    }
    this.setRadius(150);
  }

  setRadius(r) {
    this.radius = r;
    this.floor.scale.set(r, 1, r);
    if (this.glass) {
      this.glass.scale.set(r, r * 0.35, r);
      this.glass.position.y = -1.2;
    }
  }

  setFields(frame) {
    const G = frame.header.grid;
    for (const name of ["nutrients", "light", "pheromone"]) {
      const data = frame[name];
      if (!data) continue;
      let tex = this.textures[name];
      if (!tex || this.grid !== G) {
        tex?.dispose();
        tex = new THREE.DataTexture(new Uint8Array(G * G), G, G, THREE.RedFormat, THREE.UnsignedByteType);
        tex.magFilter = THREE.LinearFilter;
        tex.minFilter = THREE.LinearFilter;
        this.textures[name] = tex;
      }
      tex.image.data.set(data);
      tex.needsUpdate = true;
    }
    this.grid = G;
    this.uniforms.uNutrients.value = this.textures.nutrients;
    this.uniforms.uLight.value = this.textures.light;
    this.uniforms.uPheromone.value = this.textures.pheromone;
  }

  show(layer, on) {
    const idx = { nutrients: "x", light: "y", pheromone: "z" }[layer];
    this.uniforms.uShow.value[idx] = on ? 1 : 0;
  }
}
