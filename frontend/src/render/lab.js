// The cellular-automaton lab rendered as a glowing 3D height field:
// Lenia's continuous state lifts the surface; Game of Life cells glow on a grid.
import * as THREE from "three";

const SIZE = 240;

export class LabView {
  constructor(stage) {
    this.stage = stage;
    this.group = new THREE.Group();
    this.group.visible = false;
    stage.scene.add(this.group);
    this.size = 0;
    this.mode = "lenia";
    this.texture = null;
    this.uniforms = {
      uGrid: { value: null },
      uTexel: { value: new THREE.Vector2(1 / 128, 1 / 128) },
      uLife: { value: 0 },
      uHeight: { value: 14 },
      uTime: stage.uniforms.uTime,
    };
    const geometry = new THREE.PlaneGeometry(SIZE, SIZE, 255, 255).rotateX(-Math.PI / 2);
    this.mesh = new THREE.Mesh(
      geometry,
      new THREE.ShaderMaterial({
        uniforms: this.uniforms,
        vertexShader: /* glsl */ `
          uniform sampler2D uGrid; uniform float uHeight; uniform float uLife;
          varying float vH; varying vec2 vUv;
          void main() {
            vUv = uv;
            float h = texture2D(uGrid, uv).r;
            vH = h;
            vec3 p = position;
            p.y += h * uHeight * (1.0 - 0.75 * uLife);
            gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
          }`,
        fragmentShader: /* glsl */ `
          uniform sampler2D uGrid; uniform vec2 uTexel; uniform float uLife; uniform float uTime;
          varying float vH; varying vec2 vUv;
          vec3 ramp(float t) {
            vec3 a = vec3(0.01, 0.03, 0.06);
            vec3 b = vec3(0.05, 0.25, 0.55);
            vec3 c = vec3(0.20, 0.85, 0.78);
            vec3 d = vec3(1.00, 0.92, 0.45);
            if (t < 0.33) return mix(a, b, t / 0.33);
            if (t < 0.66) return mix(b, c, (t - 0.33) / 0.33);
            return mix(c, d, (t - 0.66) / 0.34);
          }
          void main() {
            float h = texture2D(uGrid, vUv).r;
            float dx = texture2D(uGrid, vUv + vec2(uTexel.x, 0.0)).r - texture2D(uGrid, vUv - vec2(uTexel.x, 0.0)).r;
            float dy = texture2D(uGrid, vUv + vec2(0.0, uTexel.y)).r - texture2D(uGrid, vUv - vec2(0.0, uTexel.y)).r;
            float shade = 0.75 + 1.6 * (dx - dy);
            vec3 col = ramp(h) * shade;
            if (uLife > 0.5) {
              vec2 cell = fract(vUv / uTexel);
              float edge = smoothstep(0.0, 0.12, min(min(cell.x, cell.y), min(1.0 - cell.x, 1.0 - cell.y)));
              col = mix(vec3(0.02, 0.05, 0.07), vec3(0.45, 1.0, 0.6) * (0.85 + 0.15 * sin(uTime * 3.0)), h) * (0.55 + 0.45 * edge);
            }
            gl_FragColor = vec4(col, 1.0);
            #include <tonemapping_fragment>
            #include <colorspace_fragment>
          }`,
      }),
    );
    this.group.add(this.mesh);
    const frame = new THREE.Mesh(
      new THREE.RingGeometry(SIZE * 0.707, SIZE * 0.72, 4, 1).rotateX(-Math.PI / 2).rotateY(Math.PI / 4),
      new THREE.MeshBasicMaterial({ color: 0x4fd1c5, transparent: true, opacity: 0.35 }),
    );
    frame.position.y = -0.2;
    this.group.add(frame);
  }

  setFrame(frame) {
    const n = frame.header.size;
    if (n !== this.size) {
      this.texture?.dispose();
      this.texture = new THREE.DataTexture(new Uint8Array(n * n), n, n, THREE.RedFormat, THREE.UnsignedByteType);
      this.texture.wrapS = this.texture.wrapT = THREE.RepeatWrapping;
      this.size = n;
      this.uniforms.uTexel.value.set(1 / n, 1 / n);
    }
    const life = frame.header.mode === "life";
    this.texture.magFilter = this.texture.minFilter = life ? THREE.NearestFilter : THREE.LinearFilter;
    this.texture.image.data.set(frame.grid);
    this.texture.needsUpdate = true;
    this.uniforms.uGrid.value = this.texture;
    this.uniforms.uLife.value = life ? 1 : 0;
  }

  // Normalised grid coordinates (0..1) for a point on the plane.
  toGrid(point) {
    return { x: (point.x + SIZE / 2) / SIZE, y: (-point.z + SIZE / 2) / SIZE };
  }

  setVisible(v) {
    this.group.visible = v;
  }
}
