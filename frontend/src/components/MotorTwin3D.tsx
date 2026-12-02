import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { MotorHealthStatus } from "../types/iiot";

interface MotorTwin3DProps {
  rpm: number;
  vibrationRms: number;
  temperatureC: number;
  status: MotorHealthStatus;
  paused?: boolean;
}

const STATUS_HEX: Record<MotorHealthStatus, number> = {
  healthy: 0x10b981,
  warning: 0xf59e0b,
  critical: 0xef4444,
};

export function MotorTwin3D({
  rpm,
  vibrationRms,
  temperatureC,
  status,
  paused = false,
}: MotorTwin3DProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const stateRef = useRef({ rpm, vibrationRms, temperatureC, status, paused });
  const [webglUnavailable, setWebglUnavailable] = useState(false);

  useEffect(() => {
    stateRef.current = { rpm, vibrationRms, temperatureC, status, paused };
  }, [rpm, vibrationRms, temperatureC, status, paused]);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    } catch {
      setWebglUnavailable(true);
      return;
    }

    const w = container.clientWidth || 320;
    const h = container.clientHeight || 190;
    renderer.setSize(w, h);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;

    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.Material[] = [];
    const trackGeo = <T extends THREE.BufferGeometry>(g: T): T => {
      geometries.push(g);
      return g;
    };
    const trackMat = <T extends THREE.Material>(m: T): T => {
      materials.push(m);
      return m;
    };

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x090c12);

    const camera = new THREE.PerspectiveCamera(36, w / h, 0.1, 50);
    camera.position.set(2.45, 1.65, 2.55);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.enableZoom = false;
    controls.target.set(0, 0.45, 0);

    scene.add(new THREE.HemisphereLight(0xe2e8f0, 0x0f172a, 0.95));
    const key = new THREE.DirectionalLight(0xffffff, 1.9);
    key.position.set(3, 5, 4);
    scene.add(key);
    const rim = new THREE.DirectionalLight(0x06b6d4, 0.85);
    rim.position.set(-4, 2, -3);
    scene.add(rim);

    const grid = new THREE.GridHelper(6, 12, 0x263142, 0x151c27);
    scene.add(grid);

    const motorGroup = new THREE.Group();
    motorGroup.position.y = 0.55;

    const baseMat = trackMat(
      new THREE.MeshStandardMaterial({ color: 0x1e2633, metalness: 0.7, roughness: 0.35 })
    );
    const statorMat = trackMat(
      new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.72, roughness: 0.3 })
    );
    const steelMat = trackMat(
      new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.92, roughness: 0.18 })
    );
    const beaconMat = trackMat(
      new THREE.MeshStandardMaterial({
        color: STATUS_HEX.healthy,
        emissive: STATUS_HEX.healthy,
        emissiveIntensity: 0.9,
        roughness: 0.2,
      })
    );

    const basePlate = new THREE.Mesh(
      trackGeo(new THREE.BoxGeometry(1.4, 0.14, 1.6)),
      baseMat
    );
    basePlate.position.y = -0.48;
    motorGroup.add(basePlate);

    const statorGeo = trackGeo(new THREE.CylinderGeometry(0.46, 0.46, 1.1, 28));
    statorGeo.rotateX(Math.PI / 2);
    motorGroup.add(new THREE.Mesh(statorGeo, statorMat));

    const finGeo = trackGeo(new THREE.CylinderGeometry(0.52, 0.52, 0.045, 28));
    finGeo.rotateX(Math.PI / 2);
    for (let z = -0.42; z <= 0.42; z += 0.14) {
      const fin = new THREE.Mesh(finGeo, statorMat);
      fin.position.z = z;
      motorGroup.add(fin);
    }

    const capGeo = trackGeo(new THREE.CylinderGeometry(0.4, 0.46, 0.2, 24));
    capGeo.rotateX(Math.PI / 2);
    const frontCap = new THREE.Mesh(capGeo, baseMat);
    frontCap.position.z = 0.64;
    motorGroup.add(frontCap);

    const rearCap = new THREE.Mesh(capGeo, baseMat);
    rearCap.position.z = -0.64;
    rearCap.rotation.y = Math.PI;
    motorGroup.add(rearCap);

    const jBox = new THREE.Mesh(
      trackGeo(new THREE.BoxGeometry(0.32, 0.22, 0.34)),
      baseMat
    );
    jBox.position.set(0.26, 0.48, 0.06);
    motorGroup.add(jBox);

    const beacon = new THREE.Mesh(
      trackGeo(new THREE.TorusGeometry(0.47, 0.045, 14, 32)),
      beaconMat
    );
    beacon.position.z = 0.56;
    motorGroup.add(beacon);

    const shaftGroup = new THREE.Group();
    shaftGroup.position.z = 0.94;
    const shaftGeo = trackGeo(new THREE.CylinderGeometry(0.095, 0.095, 0.65, 20));
    shaftGeo.rotateX(Math.PI / 2);
    shaftGroup.add(new THREE.Mesh(shaftGeo, steelMat));

    const flangeGeo = trackGeo(new THREE.CylinderGeometry(0.22, 0.22, 0.14, 20));
    flangeGeo.rotateX(Math.PI / 2);
    const flange = new THREE.Mesh(flangeGeo, steelMat);
    flange.position.z = 0.18;
    shaftGroup.add(flange);

    const boltGeo = trackGeo(new THREE.BoxGeometry(0.06, 0.06, 0.18));
    for (let i = 0; i < 4; i++) {
      const a = (i * Math.PI) / 2;
      const bolt = new THREE.Mesh(boltGeo, baseMat);
      bolt.position.set(Math.cos(a) * 0.15, Math.sin(a) * 0.15, 0.18);
      shaftGroup.add(bolt);
    }
    motorGroup.add(shaftGroup);
    scene.add(motorGroup);

    const ro = new ResizeObserver(() => {
      if (!container) return;
      const nw = container.clientWidth || 320;
      const nh = container.clientHeight || 190;
      camera.aspect = nw / nh;
      camera.updateProjectionMatrix();
      renderer.setSize(nw, nh);
    });
    ro.observe(container);

    const reducedMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let rafId = 0;
    const clock = new THREE.Clock();

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      if (document.hidden) return;
      const dt = Math.min(0.05, clock.getDelta());
      const elapsed = clock.elapsedTime;
      const {
        rpm: curRpm,
        vibrationRms: vib,
        temperatureC: temp,
        status: st,
        paused: isPaused,
      } = stateRef.current;

      const animateMotion = !isPaused && !reducedMotionQuery.matches;
      if (animateMotion) {
        shaftGroup.rotation.z += dt * (curRpm / 60) * 0.5;
        const shake = Math.max(0, (vib - 0.8) * 0.022);
        motorGroup.position.x = shake > 0.001 ? Math.sin(elapsed * 64) * shake : 0;
        motorGroup.position.y =
          0.55 + (shake > 0.001 ? Math.cos(elapsed * 78) * shake * 0.7 : 0);
      } else {
        motorGroup.position.x = 0;
        motorGroup.position.y = 0.55;
      }

      const hex = STATUS_HEX[st];
      beaconMat.color.setHex(hex);
      beaconMat.emissive.setHex(hex);
      beaconMat.emissiveIntensity =
        st === "healthy" || !animateMotion
          ? 0.85
          : 0.7 + 0.9 * (0.5 + 0.5 * Math.sin(elapsed * 6.5));

      const heat = Math.max(0, Math.min(1, (temp - 58) / 30));
      statorMat.emissive.setRGB(heat * 0.7, heat * 0.15, 0);
      statorMat.emissiveIntensity = heat * 1.1;

      controls.update();
      renderer.render(scene, camera);
    };

    animate();

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
      controls.dispose();
      for (const geo of geometries) geo.dispose();
      for (const mat of materials) mat.dispose();
      renderer.dispose();
    };
  }, []);

  if (webglUnavailable) {
    return (
      <div className="well-3d flex h-44 items-center justify-center rounded text-xs text-[#94A3B8]">
        3D Motor Inspector (WebGL unavailable)
      </div>
    );
  }

  return (
    <div
      ref={mountRef}
      data-testid="motor-3d-twin"
      role="img"
      aria-label="Interactive 3D motor twin inspector"
      className="well-3d h-44 w-full cursor-grab overflow-hidden rounded active:cursor-grabbing"
      title="Drag to rotate 3D motor twin"
    />
  );
}
