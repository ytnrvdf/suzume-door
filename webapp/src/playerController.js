import * as THREE from "three";

// Rotunda center in Three.js coordinates (Blender (0.0, 1.2) -> Three.js (0.0, -1.2))
const ROT_CX = 0.0;
const ROT_CZ = -1.2;

// Radii matching geometry_environment.py & geometry_ruins_detail.py
const COURTYARD_MAX_R = 17.35; // strictly inside walls, conservatory glass & valley gap
const CORRIDOR_MIN_R = 19.72;  // clear of inner gallery columns & windowsills
const CORRIDOR_MAX_R = 23.32;  // strictly inside outer rear wall (never exits through rear breaches!)

// Grand arched entrance portals connecting the flooded courtyard <-> hollow ruined interior corridor
// Right wing: RightRotunda_GrandDoors_3 (center 77.25°), Left wing: LeftRotunda_GrandDoors_1 (center 115.0°)
const ENTRANCE_PORTALS = [
  { name: "Right Wing Entrance", thetaMin: 75.3, thetaMax: 79.3 },
  { name: "Left Wing Entrance",  thetaMin: 113.0, thetaMax: 117.0 },
];

// Interior rainwater puddles (for wet splash footsteps even inside the ruined corridor!)
const INTERIOR_PUDDLES = [
  { theta: 115.0, r: 21.6, rad: 2.0 },
  { theta: 148.0, r: 21.8, rad: 2.3 },
  { theta: 60.0,  r: 21.5, rad: 1.9 },
  { theta: 88.0,  r: 22.2, rad: 1.7 },
];

// Precompute 16 dome steel column colliders at R_DOME = 15.8m
const DOME_COLUMNS = Array.from({ length: 16 }, (_, k) => {
  const th = ((k + 0.5) * 22.5 * Math.PI) / 180;
  const bx = 15.8 * Math.cos(th);
  const by = 1.2 + 15.8 * Math.sin(th);
  return { x: bx, z: -by, r: 0.42 };
});

// Helper: convert Three.js (x, z) to Blender rotunda polar (r, thetaDeg in [0, 360))
function toRotundaPolar(x, z) {
  const bx = x - ROT_CX;
  const by = -z - 1.2;
  const r = Math.hypot(bx, by);
  let thetaDeg = (Math.atan2(by, bx) * 180) / Math.PI;
  if (thetaDeg < 0) thetaDeg += 360;
  return { r, thetaDeg, bx, by };
}

function fromRotundaPolar(r, thetaDeg) {
  const rad = (thetaDeg * Math.PI) / 180;
  const bx = r * Math.cos(rad);
  const by = 1.2 + r * Math.sin(rad);
  return { x: bx, z: -by };
}

function inAnyPortal(thetaDeg) {
  for (const p of ENTRANCE_PORTALS) {
    if (thetaDeg >= p.thetaMin && thetaDeg <= p.thetaMax) return true;
  }
  return false;
}

/**
 * First-person walkable controller with:
 * - Subtle vertical head-bob & gentle lateral sway while walking ("top-down subtle jiggle")
 * - Step-synced footstep events (water splash in courtyard / interior puddles vs concrete rubble indoors)
 * - Strict indoor rotunda + ruined gallery walkability bounds (impossible to leave outside!)
 * - Solid collision against Hero Door jambs, brick ruin corner, dome pillars, and closed door leaf
 */
export class PlayerController {
  constructor(camera, domElement, doorController, audioManager, waterSystem) {
    this.camera = camera;
    this.domElement = domElement;
    this.door = doorController;
    this.audio = audioManager;
    this.water = waterSystem;

    // Start in the flooded courtyard facing the freestanding hero door (iconic Suzume view!)
    this.pos = new THREE.Vector3(0.0, 0.0, 6.25);
    this.eyeBaseHeight = 1.56;
    this.camera.position.set(this.pos.x, this.eyeBaseHeight, this.pos.z);
    this.camera.lookAt(0.0, 1.42, 0.0);

    // Left-click drag look state (no automatic pointer lock!)
    this._euler = new THREE.Euler(0, 0, 0, "YXZ");
    this._euler.setFromQuaternion(this.camera.quaternion, "YXZ");
    this.yaw = this._euler.y;
    this.pitch = this._euler.x;
    this.isDragging = false;
    this.lastPointerX = 0;
    this.lastPointerY = 0;
    this.lookSensitivity = 0.0028;

    // Movement state
    this.keys = { forward: false, backward: false, left: false, right: false, sprint: false };
    this.velocity = new THREE.Vector3();
    this.walkSpeed = 2.65;
    this.sprintSpeed = 4.15;

    // Subtle head-bob (top-down vertical jiggle + micro sway) & footstep sync
    this.bobPhase = 0;
    this.bobWeight = 0;
    this.lastStepHalfCycle = 0;
    this.stepSide = 1;

    // Zone tracking: "courtyard" | "stairs" | "interior"
    this.zone = "courtyard";
    this.zoneLabel = "Flooded Courtyard";
    this.floorY = 0.0;

    this.forwardVec = new THREE.Vector3();
    this.rightVec = new THREE.Vector3();
    this.moveDir = new THREE.Vector3();

    this.bindEvents();
  }

  bindEvents() {
    window.addEventListener("keydown", (e) => {
      switch (e.code) {
        case "KeyW":
        case "ArrowUp":
          this.keys.forward = true;
          break;
        case "KeyS":
        case "ArrowDown":
          this.keys.backward = true;
          break;
        case "KeyA":
        case "ArrowLeft":
          this.keys.left = true;
          break;
        case "KeyD":
        case "ArrowRight":
          this.keys.right = true;
          break;
        case "ShiftLeft":
        case "ShiftRight":
          this.keys.sprint = true;
          break;
      }
    });

    window.addEventListener("keyup", (e) => {
      switch (e.code) {
        case "KeyW":
        case "ArrowUp":
          this.keys.forward = false;
          break;
        case "KeyS":
        case "ArrowDown":
          this.keys.backward = false;
          break;
        case "KeyA":
        case "ArrowLeft":
          this.keys.left = false;
          break;
        case "KeyD":
        case "ArrowRight":
          this.keys.right = false;
          break;
        case "ShiftLeft":
        case "ShiftRight":
          this.keys.sprint = false;
          break;
      }
    });

    window.addEventListener("blur", () => {
      this.keys.forward = this.keys.backward = this.keys.left = this.keys.right = this.keys.sprint = false;
      this.endDrag();
    });

    // Left-click and drag on the 3D canvas to look around smoothly
    this.domElement.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      this.isDragging = true;
      this.lastPointerX = e.clientX;
      this.lastPointerY = e.clientY;
      this.domElement.classList.add("dragging");
      if (this.domElement.setPointerCapture) {
        try {
          this.domElement.setPointerCapture(e.pointerId);
        } catch {
          // ignore if capture is unavailable
        }
      }
    });

    window.addEventListener("pointermove", (e) => {
      if (!this.isDragging) return;
      const dx = e.clientX - this.lastPointerX;
      const dy = e.clientY - this.lastPointerY;
      this.lastPointerX = e.clientX;
      this.lastPointerY = e.clientY;

      this.yaw -= dx * this.lookSensitivity;
      this.pitch = THREE.MathUtils.clamp(
        this.pitch - dy * this.lookSensitivity * 0.88,
        -1.42,
        1.42
      );

      this._euler.set(this.pitch, this.yaw, 0, "YXZ");
      this.camera.quaternion.setFromEuler(this._euler);
    });

    window.addEventListener("pointerup", (e) => {
      if (e.button === 0) this.endDrag();
    });

    window.addEventListener("pointercancel", () => {
      this.endDrag();
    });
  }

  endDrag() {
    this.isDragging = false;
    this.domElement.classList.remove("dragging");
  }

  /**
   * Resolves circle vs AABB push-out on XZ plane.
   */
  pushOutBox(x, z, minX, maxX, minZ, maxZ, radius) {
    const cx = Math.max(minX, Math.min(x, maxX));
    const cz = Math.max(minZ, Math.min(z, maxZ));
    const dx = x - cx;
    const dz = z - cz;
    const distSq = dx * dx + dz * dz;
    if (distSq < radius * radius) {
      const dist = Math.sqrt(distSq);
      if (dist > 1e-5) {
        const push = radius - dist;
        return { x: x + (dx / dist) * push, z: z + (dz / dist) * push };
      } else {
        // Inside AABB: push along shallowest axis
        const penL = Math.abs(x - minX);
        const penR = Math.abs(maxX - x);
        const penT = Math.abs(z - minZ);
        const penB = Math.abs(maxZ - z);
        const m = Math.min(penL, penR, penT, penB);
        if (m === penL) return { x: minX - radius, z };
        if (m === penR) return { x: maxX + radius, z };
        if (m === penT) return { x, z: minZ - radius };
        return { x, z: maxZ + radius };
      }
    }
    return { x, z };
  }

  /**
   * Enforces strict inside-only walkability:
   * - Full circular flooded courtyard (R <= 17.35m)
   * - Smooth entry through the two half-open grand arched doorways into the hollow ruined building corridor
   * - Full ruined curved gallery interior (R in [19.72m, 23.32m], theta in [46.5°, 190°]), strictly blocking exit outside!
   * - Colliders for hero door frame, closed door leaf, brick corner ruin, dome columns, and interior partitions
   */
  constrainPosition(prevX, prevZ, nextX, nextZ) {
    const playerRadius = 0.34;
    let x = nextX;
    let z = nextZ;

    // 1. Hero Door static frame jambs, left brick L-corner, right brick stub & closed door leaf
    // Use a slightly slimmer radius against the inner doorframe jambs so stepping through the open doorway feels effortless
    const jambRadius = 0.25;
    // Left jamb + broken stacked brick front wall (Blender X in [-1.22, -0.515], Y in [-0.14, +0.14])
    ({ x, z } = this.pushOutBox(x, z, -1.24, -0.515, -0.15, 0.15, jambRadius));
    // Left return brick L-wall (Blender X in [-1.10, -0.82], Y in [0.0, 0.96] -> Three Z in [-0.96, 0.0])
    ({ x, z } = this.pushOutBox(x, z, -1.10, -0.82, -0.96, 0.04, playerRadius));
    // Right jamb + 2-course brick stub (Blender X in [+0.515, +0.92], Y in [-0.14, +0.14])
    ({ x, z } = this.pushOutBox(x, z, 0.515, 0.92, -0.15, 0.15, jambRadius));

    // Closed Hero Door leaf barrier (becomes passable once opened > ~35°!)
    if (!this.door.isPassable()) {
      ({ x, z } = this.pushOutBox(x, z, -0.52, 0.52, -0.07, 0.07, playerRadius));
    }

    // 2. 16 Rusted Steel Dome Columns around R = 15.8m
    for (const col of DOME_COLUMNS) {
      const dx = x - col.x;
      const dz = z - col.z;
      const minD = col.r + playerRadius;
      const dSq = dx * dx + dz * dz;
      if (dSq < minD * minD && dSq > 1e-6) {
        const d = Math.sqrt(dSq);
        x = col.x + (dx / d) * minD;
        z = col.z + (dz / d) * minD;
      }
    }

    // 3. Rotunda Perimeter & Hollow Interior Corridor Bounds
    const prevP = toRotundaPolar(prevX, prevZ);
    const curP = toRotundaPolar(x, z);

    const prevInCorridor = prevP.r > 18.55;
    const prevInPortalBand = inAnyPortal(prevP.thetaDeg);
    const curInPortalBand = inAnyPortal(curP.thetaDeg);

    // Check if inside the recessed center alcove (theta 81.5°..97.5°): inner wall sits deeper at R = 20.55m
    const innerCorridorMinR =
      curP.thetaDeg >= 81.5 && curP.thetaDeg <= 97.5 ? 20.55 : CORRIDOR_MIN_R;

    if (!prevInCorridor) {
      // Currently in courtyard or climbing entrance stairs
      if (curP.r > COURTYARD_MAX_R) {
        if (curInPortalBand) {
          // Allowed to walk smoothly up the grand arched entrance steps into the interior corridor!
          if (curP.r > CORRIDOR_MAX_R) {
            const clamped = fromRotundaPolar(CORRIDOR_MAX_R, curP.thetaDeg);
            x = clamped.x;
            z = clamped.z;
          }
        } else if (prevP.r > COURTYARD_MAX_R + 0.05 && prevInPortalBand) {
          // Inside the doorway jamb passage: clamp theta inside the portal jambs so you don't clip sideways into wall!
          const portal = ENTRANCE_PORTALS.find(
            (p) => prevP.thetaDeg >= p.thetaMin - 1.5 && prevP.thetaDeg <= p.thetaMax + 1.5
          );
          if (portal) {
            const clampedTh = THREE.MathUtils.clamp(curP.thetaDeg, portal.thetaMin, portal.thetaMax);
            const clamped = fromRotundaPolar(curP.r, clampedTh);
            x = clamped.x;
            z = clamped.z;
          }
        } else {
          // Strictly clamp inside the circular courtyard basin (cannot leave through walls, conservatory, or valley gap!)
          const clamped = fromRotundaPolar(COURTYARD_MAX_R, curP.thetaDeg);
          x = clamped.x;
          z = clamped.z;
        }
      }
    } else {
      // Inside the hollow ruined building corridor!
      let r = curP.r;
      let th = curP.thetaDeg;

      // Clamp outer wall strictly so player can NEVER walk outside through collapsed rear wall breaches!
      if (r > CORRIDOR_MAX_R) {
        r = CORRIDOR_MAX_R;
      }

      // Clamp corridor angular end-caps (Right end cap at 44°, Left end cap at 193°)
      th = THREE.MathUtils.clamp(th, 46.8, 190.2);

      // Solid closed interior end-wall at theta = 104.0° (divides Right+Center gallery from Left gallery)
      if (prevP.thetaDeg < 104.0 && th > 102.7) {
        th = 102.7;
      } else if (prevP.thetaDeg > 104.0 && th < 105.3) {
        th = 105.3;
      }

      // Open archway interior partitions at 48°, 127°, 141°, 165° (passable in center r in [20.7, 22.3])
      for (const partTh of [48.0, 127.0, 141.0, 165.0]) {
        const crossed =
          (prevP.thetaDeg < partTh && th >= partTh - 1.0) ||
          (prevP.thetaDeg > partTh && th <= partTh + 1.0);
        if (crossed && (r < 20.65 || r > 22.35)) {
          th = prevP.thetaDeg < partTh ? partTh - 1.0 : partTh + 1.0;
        }
      }

      // Stepping back out to the courtyard is ONLY allowed through the two open grand arched doorways!
      if (r < innerCorridorMinR && !inAnyPortal(th)) {
        r = innerCorridorMinR;
      }

      const clamped = fromRotundaPolar(r, th);
      x = clamped.x;
      z = clamped.z;
    }

    return { x, z };
  }

  /**
   * Computes smooth ground elevation & current acoustic surface zone ("water" vs "interior").
   */
  evaluateSurface(x, z) {
    const p = toRotundaPolar(x, z);

    if (p.r <= COURTYARD_MAX_R + 0.12) {
      this.zone = "courtyard";
      this.zoneLabel = "Flooded Courtyard";
      return { floorY: 0.0, acousticSurface: "water", puddleFactor: 1.0 };
    }

    if (p.r < 19.35) {
      // Climbing the concrete entrance steps between courtyard (0.0m) and interior corridor (0.16m)
      const t = THREE.MathUtils.clamp((p.r - (COURTYARD_MAX_R + 0.12)) / (19.35 - (COURTYARD_MAX_R + 0.12)), 0, 1);
      this.zone = "stairs";
      this.zoneLabel = "Grand Arched Entrance";
      return { floorY: t * 0.16, acousticSurface: t < 0.35 ? "water" : "interior", puddleFactor: 0.65 };
    }

    // Inside the ruined curved resort corridor!
    this.zone = "interior";
    this.zoneLabel = p.thetaDeg < 104 ? "Ruined Gallery (East Wing)" : "Ruined Gallery (West Wing)";

    // Check if stepping inside one of the shallow interior rainwater puddles under the collapsed ceiling!
    for (const pud of INTERIOR_PUDDLES) {
      const pudPos = fromRotundaPolar(pud.r, pud.theta);
      if (Math.hypot(x - pudPos.x, z - pudPos.z) < pud.rad) {
        return { floorY: 0.165, acousticSurface: "puddle", puddleFactor: 0.72 };
      }
    }

    return { floorY: 0.16, acousticSurface: "interior", puddleFactor: 0.0 };
  }

  update(dt, canMove = true) {
    const safeDt = Math.min(dt, 0.05);

    if (canMove) {
      // Planar camera forward & right directions
      this.camera.getWorldDirection(this.forwardVec);
      this.forwardVec.y = 0;
      if (this.forwardVec.lengthSq() > 1e-6) this.forwardVec.normalize();
      this.rightVec.crossVectors(this.forwardVec, THREE.Object3D.DEFAULT_UP).normalize();

      this.moveDir.set(0, 0, 0);
      if (this.keys.forward) this.moveDir.add(this.forwardVec);
      if (this.keys.backward) this.moveDir.sub(this.forwardVec);
      if (this.keys.right) this.moveDir.add(this.rightVec);
      if (this.keys.left) this.moveDir.sub(this.rightVec);

      const isInputMoving = this.moveDir.lengthSq() > 1e-4;
      if (isInputMoving) {
        this.moveDir.normalize();
      }

      const targetSpeed = this.keys.sprint ? this.sprintSpeed : this.walkSpeed;
      const targetVx = isInputMoving ? this.moveDir.x * targetSpeed : 0;
      const targetVz = isInputMoving ? this.moveDir.z * targetSpeed : 0;

      // Smooth responsive acceleration & water drag deceleration
      const accel = isInputMoving ? 10.5 : 12.0;
      this.velocity.x += (targetVx - this.velocity.x) * Math.min(1, safeDt * accel);
      this.velocity.z += (targetVz - this.velocity.z) * Math.min(1, safeDt * accel);

      const prevX = this.pos.x;
      const prevZ = this.pos.z;
      const nextX = prevX + this.velocity.x * safeDt;
      const nextZ = prevZ + this.velocity.z * safeDt;

      const resolved = this.constrainPosition(prevX, prevZ, nextX, nextZ);
      this.pos.x = resolved.x;
      this.pos.z = resolved.z;
    } else {
      // Smoothly bleed off velocity when paused
      this.velocity.multiplyScalar(Math.max(0, 1 - safeDt * 12));
    }

    const horizSpeed = Math.hypot(this.velocity.x, this.velocity.z);
    const surface = this.evaluateSurface(this.pos.x, this.pos.z);

    // Smooth elevation interpolation up/down the entrance steps
    this.floorY += (surface.floorY - this.floorY) * Math.min(1, safeDt * 10);

    // Subtle walking head-bob (gentle vertical top-down jiggle + micro lateral sway)
    const speedRatio = THREE.MathUtils.clamp(horizSpeed / this.walkSpeed, 0, 1.45);
    const targetBobWeight = horizSpeed > 0.14 ? Math.min(1.0, speedRatio) : 0.0;
    this.bobWeight += (targetBobWeight - this.bobWeight) * Math.min(1, safeDt * 9.0);

    if (this.bobWeight > 0.01) {
      // Natural walking cadence (~1.85 steps/sec normal, ~2.45 brisk)
      const stepFreq = 5.8 + (this.keys.sprint ? 1.85 : 0.0);
      this.bobPhase += safeDt * stepFreq;

      // Trigger footstep SFX + water ripple precisely at each foot-strike trough of the bob!
      const halfCycle = Math.floor((this.bobPhase + Math.PI * 0.5) / Math.PI);
      if (halfCycle > this.lastStepHalfCycle && horizSpeed > 0.35) {
        this.lastStepHalfCycle = halfCycle;
        this.stepSide = -this.stepSide;

        if (surface.acousticSurface === "water") {
          this.audio.playFootstep("water", this.keys.sprint ? 1.0 : 0.78);
          if (this.water) {
            const footOffsetX = this.rightVec.x * this.stepSide * 0.16;
            const footOffsetZ = this.rightVec.z * this.stepSide * 0.16;
            this.water.spawnRipple(this.pos.x + footOffsetX, this.pos.z + footOffsetZ, this.keys.sprint ? 1.15 : 0.85);
          }
        } else if (surface.acousticSurface === "puddle") {
          this.audio.playFootstep("water", 0.52);
          if (this.water) {
            this.water.spawnRipple(this.pos.x, this.pos.z, 0.55);
          }
        } else {
          this.audio.playFootstep("interior", this.keys.sprint ? 0.95 : 0.72);
        }
      }
    }

    // Subtle vertical top-down bounce (~3.4 cm amplitude) + whisper-light lateral sway (~1.1 cm)
    const bobVertical = Math.sin(this.bobPhase * 2.0) * 0.034 * this.bobWeight;
    const bobLateral = Math.cos(this.bobPhase) * 0.011 * this.bobWeight;

    // Update ambient room crossfade (outdoor breeze vs indoor corridor resonance)
    this.audio.setInteriorBlend(this.zone === "interior" ? 1.0 : 0.0, safeDt);

    // Apply final camera position with subtle head-bob
    this.camera.position.set(
      this.pos.x + this.rightVec.x * bobLateral,
      this.floorY + this.eyeBaseHeight + bobVertical,
      this.pos.z + this.rightVec.z * bobLateral
    );

    return {
      zone: this.zone,
      zoneLabel: this.zoneLabel,
    };
  }
}
