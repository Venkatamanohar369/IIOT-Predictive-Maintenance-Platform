import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { Box, Eye } from "lucide-react";
import type { MotorHealthStatus, MotorSnapshot } from "../types/iiot";
import { Button, Panel, PanelBody, PanelHeader, StatusBadge } from "./ui/primitives";

interface FactoryDigitalTwin3DProps {
  motors: MotorSnapshot[];
  onSelectMotor: (lineId: string, motorId: string) => void;
}

interface MotorRig {
  nodeId: string;
  lineId: string;
  motorId: string;
  basePos: THREE.Vector3;
  housingGroup: THREE.Group;
  shaftGroup: THREE.Group;
  statorMat: THREE.MeshStandardMaterial;
  beaconMat: THREE.MeshStandardMaterial;
  hitboxMesh: THREE.Mesh;
}

const STATUS_HEX: Record<MotorHealthStatus, number> = {
  healthy: 0x10b981,
  warning: 0xf59e0b,
  critical: 0xef4444,
};

const LINE_Z: Record<string, number> = {
  "line-1": -3.4,
  "line-2": 0.0,
  "line-3": 3.4,
};

const MOTOR_X: Record<string, number> = {
  "motor-1": -5.4,
  "motor-2": -1.8,
  "motor-3": 1.8,
  "motor-4": 5.4,
};

type CameraPreset = "iso" | "top" | "front";

export function FactoryDigitalTwin3D({
  motors,
  onSelectMotor,
}: FactoryDigitalTwin3DProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const motorsRef = useRef<MotorSnapshot[]>(motors);
  const onSelectRef = useRef(onSelectMotor);
  const cameraPresetFnRef = useRef<((preset: CameraPreset) => void) | null>(null);

  const [hoveredMotor, setHoveredMotor] = useState<MotorSnapshot | null>(null);
  const [webglUnavailable, setWebglUnavailable] = useState<boolean>(false);
  const [preset, setPreset] = useState<CameraPreset>("iso");

  useEffect(() => {
    motorsRef.current = motors;
  }, [motors]);

  useEffect(() => {
    onSelectRef.current = onSelectMotor;
  }, [onSelectMotor]);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: false,
        powerPreference: "high-performance",
      });
    } catch {
      setWebglUnavailable(true);
      return;
    }

    const width = container.clientWidth || 800;
    const height = container.clientHeight || 300;
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;

    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x090c11);
    scene.fog = new THREE.Fog(0x090c11, 20, 42);

    const camera = new THREE.PerspectiveCamera(38, width / height, 0.1, 100);
    camera.position.set(11.5, 9.2, 12.2);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.target.set(0, 0.4, 0);
    controls.minDistance = 6;
    controls.maxDistance = 24;
    controls.maxPolarAngle = Math.PI / 2.15;

    cameraPresetFnRef.current = (nextPreset: CameraPreset) => {
      if (nextPreset === "iso") {
        camera.position.set(11.5, 9.2, 12.2);
      } else if (nextPreset === "top") {
        camera.position.set(0.01, 16.5, 0.01);
      } else {
        camera.position.set(0, 4.4, 15.5);
      }
      controls.target.set(0, 0.4, 0);
      controls.update();
    };

    // Studio industrial 3-point lighting
    const hemiLight = new THREE.HemisphereLight(0xcbd5e1, 0x0f172a, 0.85);
    scene.add(hemiLight);

    const keyLight = new THREE.DirectionalLight(0xf8fafc, 1.8);
    keyLight.position.set(9, 14, 8);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(1024, 1024);
    keyLight.shadow.camera.near = 2;
    keyLight.shadow.camera.far = 35;
    keyLight.shadow.camera.left = -11;
    keyLight.shadow.camera.right = 11;
    keyLight.shadow.camera.top = 10;
    keyLight.shadow.camera.bottom = -10;
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x06b6d4, 0.75);
    rimLight.position.set(-10, 6, -9);
    scene.add(rimLight);

    // Shop floor & grid
    const floorGeo = new THREE.PlaneGeometry(36, 26);
    const floorMat = new THREE.MeshStandardMaterial({
      color: 0x0b0f16,
      roughness: 0.92,
      metalness: 0.1,
    });
    const floorMesh = new THREE.Mesh(floorGeo, floorMat);
    floorMesh.rotation.x = -Math.PI / 2;
    floorMesh.receiveShadow = true;
    scene.add(floorMesh);

    const grid = new THREE.GridHelper(28, 28, 0x263142, 0x151c27);
    grid.position.y = 0.005;
    scene.add(grid);

    // Shared materials
    const railMat = new THREE.MeshStandardMaterial({
      color: 0x273140,
      metalness: 0.72,
      roughness: 0.34,
    });
    const beltMat = new THREE.MeshStandardMaterial({
      color: 0x11161f,
      metalness: 0.15,
      roughness: 0.85,
    });
    const rollerMat = new THREE.MeshStandardMaterial({
      color: 0x475569,
      metalness: 0.8,
      roughness: 0.25,
    });
    const endBellMat = new THREE.MeshStandardMaterial({
      color: 0x1e2633,
      metalness: 0.65,
      roughness: 0.38,
    });
    const shaftMat = new THREE.MeshStandardMaterial({
      color: 0xcbd5e1,
      metalness: 0.9,
      roughness: 0.2,
    });

    // Animated belt slat markers per conveyor line
    const beltMarkers: THREE.Mesh[] = [];
    const rollerGeo = new THREE.CylinderGeometry(0.11, 0.11, 1.15, 14);
    rollerGeo.rotateX(Math.PI / 2);

    (["line-1", "line-2", "line-3"] as const).forEach((lineId) => {
      const z = LINE_Z[lineId];
      const lineGroup = new THREE.Group();
      lineGroup.position.set(0, 0, z);

      // Conveyor bed & rails
      const bed = new THREE.Mesh(new THREE.BoxGeometry(14.8, 0.14, 1.18), beltMat);
      bed.position.y = 0.44;
      bed.castShadow = true;
      bed.receiveShadow = true;
      lineGroup.add(bed);

      const railFront = new THREE.Mesh(new THREE.BoxGeometry(15.0, 0.24, 0.1), railMat);
      railFront.position.set(0, 0.46, 0.64);
      railFront.castShadow = true;
      lineGroup.add(railFront);

      const railBack = new THREE.Mesh(new THREE.BoxGeometry(15.0, 0.24, 0.1), railMat);
      railBack.position.set(0, 0.46, -0.64);
      railBack.castShadow = true;
      lineGroup.add(railBack);

      // Support legs
      [-6.5, -2.2, 2.2, 6.5].forEach((lx) => {
        [-0.56, 0.56].forEach((lz) => {
          const leg = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.42, 0.14), railMat);
          leg.position.set(lx, 0.21, lz);
          leg.castShadow = true;
          lineGroup.add(leg);
        });
      });

      // Conveyor rollers
      for (let rx = -7.1; rx <= 7.11; rx += 1.42) {
        const roller = new THREE.Mesh(rollerGeo, rollerMat);
        roller.position.set(rx, 0.44, 0);
        lineGroup.add(roller);
      }

      // Moving slat markers along the belt
      for (let mx = -6.8; mx <= 6.8; mx += 1.7) {
        const marker = new THREE.Mesh(
          new THREE.BoxGeometry(0.14, 0.03, 0.96),
          new THREE.MeshStandardMaterial({
            color: 0x334155,
            metalness: 0.4,
            roughness: 0.5,
          })
        );
        marker.position.set(mx, 0.525, 0);
        lineGroup.add(marker);
        beltMarkers.push(marker);
      }

      scene.add(lineGroup);
    });

    // Build 12 detailed 3D induction motor rigs
    const rigs: MotorRig[] = [];
    const hitboxes: THREE.Mesh[] = [];

    const statorGeo = new THREE.CylinderGeometry(0.42, 0.42, 0.92, 24);
    statorGeo.rotateX(Math.PI / 2);

    const finGeo = new THREE.CylinderGeometry(0.47, 0.47, 0.04, 24);
    finGeo.rotateX(Math.PI / 2);

    const endBellGeo = new THREE.CylinderGeometry(0.38, 0.42, 0.18, 20);
    endBellGeo.rotateX(Math.PI / 2);

    const beaconGeo = new THREE.TorusGeometry(0.44, 0.045, 12, 28);

    const shaftGeo = new THREE.CylinderGeometry(0.085, 0.085, 0.62, 16);
    shaftGeo.rotateX(Math.PI / 2);

    const couplingFlangeGeo = new THREE.CylinderGeometry(0.18, 0.18, 0.12, 16);
    couplingFlangeGeo.rotateX(Math.PI / 2);

    Object.entries(LINE_Z).forEach(([lineId, z]) => {
      Object.entries(MOTOR_X).forEach(([motorId, x]) => {
        const nodeId = `${lineId}/${motorId}`;
        const basePos = new THREE.Vector3(x, 0, z + 1.32);

        const root = new THREE.Group();
        root.position.copy(basePos);

        // Plinth / baseplate
        const basePlate = new THREE.Mesh(
          new THREE.BoxGeometry(1.15, 0.14, 1.3),
          endBellMat
        );
        basePlate.position.y = 0.07;
        basePlate.castShadow = true;
        basePlate.receiveShadow = true;
        root.add(basePlate);

        const housingGroup = new THREE.Group();
        housingGroup.position.y = 0.56;

        const statorMat = new THREE.MeshStandardMaterial({
          color: 0x334155,
          metalness: 0.68,
          roughness: 0.32,
          emissive: 0x000000,
        });

        const stator = new THREE.Mesh(statorGeo, statorMat);
        stator.castShadow = true;
        housingGroup.add(stator);

        // Cooling fins
        for (let f = -0.34; f <= 0.34; f += 0.135) {
          const fin = new THREE.Mesh(finGeo, statorMat);
          fin.position.z = f;
          fin.castShadow = true;
          housingGroup.add(fin);
        }

        // Front & rear bearing caps
        const frontCap = new THREE.Mesh(endBellGeo, endBellMat);
        frontCap.position.z = -0.52;
        frontCap.castShadow = true;
        housingGroup.add(frontCap);

        const rearCap = new THREE.Mesh(endBellGeo, endBellMat);
        rearCap.position.z = 0.52;
        rearCap.rotation.y = Math.PI;
        rearCap.castShadow = true;
        housingGroup.add(rearCap);

        // Junction box on top
        const jBox = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.2, 0.28), endBellMat);
        jBox.position.set(0.22, 0.44, 0.08);
        jBox.castShadow = true;
        housingGroup.add(jBox);

        // Status beacon collar around drive-end bearing
        const beaconMat = new THREE.MeshStandardMaterial({
          color: STATUS_HEX.healthy,
          emissive: STATUS_HEX.healthy,
          emissiveIntensity: 0.85,
          roughness: 0.25,
        });
        const beacon = new THREE.Mesh(beaconGeo, beaconMat);
        beacon.position.z = -0.49;
        housingGroup.add(beacon);

        // Rotating shaft + coupling flange pointing toward conveyor
        const shaftGroup = new THREE.Group();
        shaftGroup.position.z = -0.82;

        const shaft = new THREE.Mesh(shaftGeo, shaftMat);
        shaftGroup.add(shaft);

        const flange = new THREE.Mesh(couplingFlangeGeo, shaftMat);
        flange.position.z = -0.18;
        shaftGroup.add(flange);

        // Keyway bolt indicators so shaft rotation is visually crisp
        for (let b = 0; b < 4; b++) {
          const angle = (b * Math.PI) / 2;
          const bolt = new THREE.Mesh(
            new THREE.BoxGeometry(0.05, 0.05, 0.16),
            railMat
          );
          bolt.position.set(Math.cos(angle) * 0.13, Math.sin(angle) * 0.13, -0.18);
          shaftGroup.add(bolt);
        }

        housingGroup.add(shaftGroup);
        root.add(housingGroup);

        // Invisible click/hover hitbox
        const hitboxMesh = new THREE.Mesh(
          new THREE.BoxGeometry(1.3, 1.2, 1.7),
          new THREE.MeshBasicMaterial({ visible: false })
        );
        hitboxMesh.position.y = 0.6;
        hitboxMesh.userData = { nodeId, lineId, motorId };
        root.add(hitboxMesh);

        scene.add(root);
        hitboxes.push(hitboxMesh);
        rigs.push({
          nodeId,
          lineId,
          motorId,
          basePos,
          housingGroup,
          shaftGroup,
          statorMat,
          beaconMat,
          hitboxMesh,
        });
      });
    });

    // Raycaster for hover + click navigation
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2(-99, -99);
    let hoveredNodeId: string | null = null;
    let pointerDownPos: { x: number; y: number } | null = null;

    function updatePointer(evt: PointerEvent) {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((evt.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((evt.clientY - rect.top) / rect.height) * 2 + 1;
    }

    const handlePointerMove = (evt: PointerEvent) => {
      updatePointer(evt);
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(hitboxes, false);
      const hitNode = hits[0]?.object.userData.nodeId as string | undefined;
      hoveredNodeId = hitNode ?? null;
      renderer.domElement.style.cursor = hoveredNodeId ? "pointer" : "grab";
      if (hoveredNodeId) {
        const snap = motorsRef.current.find((m) => m.node_id === hoveredNodeId) ?? null;
        setHoveredMotor(snap);
      } else {
        setHoveredMotor(null);
      }
    };

    const handlePointerDown = (evt: PointerEvent) => {
      pointerDownPos = { x: evt.clientX, y: evt.clientY };
    };

    const handlePointerUp = (evt: PointerEvent) => {
      if (!pointerDownPos) return;
      const dx = evt.clientX - pointerDownPos.x;
      const dy = evt.clientY - pointerDownPos.y;
      pointerDownPos = null;
      if (Math.hypot(dx, dy) > 6) return; // Dragged orbit, not a click

      updatePointer(evt);
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(hitboxes, false);
      const data = hits[0]?.object.userData as
        | { lineId: string; motorId: string }
        | undefined;
      if (data) {
        onSelectRef.current(data.lineId, data.motorId);
      }
    };

    renderer.domElement.addEventListener("pointermove", handlePointerMove);
    renderer.domElement.addEventListener("pointerdown", handlePointerDown);
    renderer.domElement.addEventListener("pointerup", handlePointerUp);

    const resizeObserver = new ResizeObserver(() => {
      if (!container) return;
      const w = container.clientWidth || 800;
      const h = container.clientHeight || 300;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
    resizeObserver.observe(container);

    let rafId = 0;
    const clock = new THREE.Clock();

    const animate = () => {
      rafId = requestAnimationFrame(animate);
      const dt = Math.min(0.05, clock.getDelta());
      const elapsed = clock.elapsedTime;

      // Scroll conveyor markers smoothly
      for (const marker of beltMarkers) {
        marker.position.x += dt * 1.1;
        if (marker.position.x > 6.8) {
          marker.position.x = -6.8;
        }
      }

      const snapMap = new Map(motorsRef.current.map((m) => [m.node_id, m]));
      for (const rig of rigs) {
        const snap = snapMap.get(rig.nodeId);
        const rpm = snap?.rpm ?? 1450;
        const vib = snap?.vibration_rms ?? 0.5;
        const temp = snap?.temperature_c ?? 44;
        const status = snap?.status ?? "healthy";

        // Spin shaft proportional to real RPM (scaled for clean 60fps legibility)
        rig.shaftGroup.rotation.z -= dt * (rpm / 60) * 0.45;

        // Live physical housing micro-vibration scaled by RMS
        const shakeAmp = Math.max(0, (vib - 0.85) * 0.018);
        if (shakeAmp > 0.001) {
          rig.housingGroup.position.x = Math.sin(elapsed * 58 + rig.basePos.x) * shakeAmp;
          rig.housingGroup.position.y =
            0.56 + Math.cos(elapsed * 73 + rig.basePos.z) * shakeAmp * 0.7;
        } else {
          rig.housingGroup.position.x = 0;
          rig.housingGroup.position.y = 0.56;
        }

        // Status beacon color + pulse on warning/critical
        const targetColor = STATUS_HEX[status];
        rig.beaconMat.color.setHex(targetColor);
        rig.beaconMat.emissive.setHex(targetColor);
        const pulse =
          status === "healthy"
            ? 0.75
            : 0.7 + 0.9 * (0.5 + 0.5 * Math.sin(elapsed * 6.5));
        rig.beaconMat.emissiveIntensity = hoveredNodeId === rig.nodeId ? 1.8 : pulse;

        // Thermal emissive glow on stator above 58°C
        const heatRatio = Math.max(0, Math.min(1, (temp - 58) / 30));
        rig.statorMat.emissive.setRGB(heatRatio * 0.65, heatRatio * 0.14, 0);
        rig.statorMat.emissiveIntensity = heatRatio * 1.1;
      }

      controls.update();
      renderer.render(scene, camera);
    };

    animate();

    return () => {
      cancelAnimationFrame(rafId);
      resizeObserver.disconnect();
      renderer.domElement.removeEventListener("pointermove", handlePointerMove);
      renderer.domElement.removeEventListener("pointerdown", handlePointerDown);
      renderer.domElement.removeEventListener("pointerup", handlePointerUp);
      controls.dispose();
      renderer.dispose();
    };
  }, []);

  function applyPreset(next: CameraPreset) {
    setPreset(next);
    cameraPresetFnRef.current?.(next);
  }

  return (
    <Panel data-testid="factory-3d-twin">
      <PanelHeader>
        <div className="flex items-center gap-2">
          <Box className="h-4 w-4 text-[#06B6D4]" />
          <h2 className="text-sm font-semibold text-[#F1F5F9]">
            3D Plant Floor Digital Twin
          </h2>
          <span className="hidden text-xs text-[#8B95A5] sm:inline">
            Drag to orbit · Scroll to zoom · Click any motor to inspect
          </span>
        </div>

        <div className="flex items-center gap-1">
          {(["iso", "top", "front"] as const).map((mode) => (
            <Button
              key={mode}
              variant={preset === mode ? "primary" : "secondary"}
              onClick={() => applyPreset(mode)}
              className="px-2 py-1 text-[11px] capitalize"
            >
              {mode}
            </Button>
          ))}
        </div>
      </PanelHeader>

      <PanelBody className="p-3">
        <div className="well-3d relative h-[280px] w-full overflow-hidden rounded sm:h-[320px]">
          {webglUnavailable ? (
            <div className="flex h-full flex-col items-center justify-center p-6 text-center">
              <Eye className="mb-2 h-7 w-7 text-[#06B6D4]" />
              <p className="text-xs font-medium text-[#F1F5F9]">
                3D WebGL context unavailable on this browser
              </p>
              <p className="mt-1 text-[11px] text-[#8B95A5]">
                Use the live 12-motor grid below to inspect every line and motor.
              </p>
            </div>
          ) : (
            <div ref={mountRef} className="h-full w-full" />
          )}

          {/* Live HUD overlay on hover */}
          {hoveredMotor && (
            <div className="pointer-events-none absolute top-3 left-3 rounded border border-[#262D38] bg-[#090B0E]/92 px-3 py-2 backdrop-blur-sm">
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs font-semibold text-[#F1F5F9]">
                  {hoveredMotor.node_id}
                </span>
                <StatusBadge
                  tone={
                    hoveredMotor.status === "critical"
                      ? "critical"
                      : hoveredMotor.status === "warning"
                      ? "warning"
                      : "healthy"
                  }
                >
                  {hoveredMotor.health_score.toFixed(0)}
                </StatusBadge>
              </div>
              <div className="mt-1.5 grid grid-cols-3 gap-3 font-mono text-[11px] text-[#CBD5E1] tabular-nums">
                <span>{hoveredMotor.rpm?.toFixed(0) ?? "-"} RPM</span>
                <span>{hoveredMotor.temperature_c?.toFixed(1) ?? "-"}°C</span>
                <span>{hoveredMotor.vibration_rms?.toFixed(2) ?? "-"} mm/s</span>
              </div>
            </div>
          )}

          {/* Legend */}
          <div className="pointer-events-none absolute right-3 bottom-3 flex items-center gap-3 rounded border border-[#262D38] bg-[#090B0E]/85 px-2.5 py-1 text-[10px] text-[#94A3B8]">
            <span className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-[#10B981]" />
              Nominal
            </span>
            <span className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-[#F59E0B]" />
              Warning
            </span>
            <span className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-[#EF4444]" />
              Critical
            </span>
          </div>
        </div>
      </PanelBody>
    </Panel>
  );
}
