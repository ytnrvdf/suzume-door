import * as THREE from "three";

/**
 * Interactive Hero Door Controller:
 * - Hold E: turns antique brass doorknob first, then slowly swings the freestanding door inward
 *   (if already fully open >= 95%, holding E pulls it slowly closed instead!)
 * - Hold Q: pulls the door slowly closed from any angle
 * - Emits knob-turn, door-open, door-close audio cues and gentle water ripples under the swinging leaf
 */
export class DoorController {
  constructor(hingePivot, handlePivot, audioManager, waterSystem) {
    this.hingePivot = hingePivot;
    this.handlePivot = handlePivot;
    this.audio = audioManager;
    this.water = waterSystem;

    // 0 = fully closed, 1 = fully swung open inward (-102 deg around Y)
    this.openFraction = 0.0;
    this.maxOpenAngle = THREE.MathUtils.degToRad(-102);

    // Doorknob twist 0..1 (rotates around spindle axis Z in Three.js Y-up)
    this.knobTwist = 0.0;
    this.maxKnobAngle = THREE.MathUtils.degToRad(38);

    // Base rotations captured from GLB so we preserve any initial transform cleanly
    this.baseHingeRotY = hingePivot ? hingePivot.rotation.y : 0;
    this.baseKnobRotZ = handlePivot ? handlePivot.rotation.z : 0;

    // Interaction state
    this.holdOpenKey = false; // E
    this.holdCloseKey = false; // Q
    this.eHoldDirection = 1; // +1 opening, -1 closing (locked when E is pressed down)
    this.isMoving = false;
    this.moveDirection = 0; // +1 opening, -1 closing, 0 idle
    this.knobUnlatchPlayed = false;
    this.closeLatchPlayed = true;
    this.rippleCooldown = 0;
    this.inRange = false;

    this.doorCenter = new THREE.Vector3(0, 1.15, 0);
    this.tmpVec = new THREE.Vector3();

    this.bindKeys();
  }

  bindKeys() {
    window.addEventListener("keydown", (e) => {
      if (e.repeat) return;
      if (e.code === "KeyE") {
        this.holdOpenKey = true;
        // Smart single-button behavior: if nearly fully open, holding E pulls closed!
        this.eHoldDirection = this.openFraction >= 0.94 ? -1 : 1;
      } else if (e.code === "KeyQ") {
        this.holdCloseKey = true;
      }
    });

    window.addEventListener("keyup", (e) => {
      if (e.code === "KeyE") {
        this.holdOpenKey = false;
      } else if (e.code === "KeyQ") {
        this.holdCloseKey = false;
      }
    });

    window.addEventListener("blur", () => {
      this.holdOpenKey = false;
      this.holdCloseKey = false;
    });
  }

  /** Returns true when door is open wide enough (> ~35°) for the player to walk cleanly through the frame. */
  isPassable() {
    return this.openFraction >= 0.343;
  }

  /**
   * Computes whether the player is close enough to interact with the hero door.
   */
  checkProximity(camera) {
    const dist = camera.position.distanceTo(this.doorCenter);
    if (dist > 3.15) {
      this.inRange = false;
      return false;
    }
    // Check player is roughly facing toward the door (or standing right next to it < 1.5m)
    const forward = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
    const toDoor = this.tmpVec.copy(this.doorCenter).sub(camera.position).normalize();
    this.inRange = dist < 1.55 || forward.dot(toDoor) > 0.25;
    return this.inRange;
  }

  update(dt, camera, isLocked) {
    const canInteract = isLocked && this.checkProximity(camera);

    let desiredDir = 0;
    if (canInteract) {
      if (this.holdCloseKey && !this.holdOpenKey) {
        desiredDir = -1;
      } else if (this.holdOpenKey && !this.holdCloseKey) {
        desiredDir = this.eHoldDirection;
      }
    }

    // Clamp direction if already at limit
    if (desiredDir > 0 && this.openFraction >= 1.0) desiredDir = 0;
    if (desiredDir < 0 && this.openFraction <= 0.0) desiredDir = 0;

    // 1. Animate antique brass doorknob turn first when opening from closed (or gripping to pull)
    const wantsKnobTurn = desiredDir !== 0 && (this.openFraction < 0.12 || desiredDir > 0);
    const knobTarget = wantsKnobTurn ? 1.0 : 0.0;
    const knobSpeed = wantsKnobTurn ? 7.5 : 8.0;
    this.knobTwist = THREE.MathUtils.moveTowards
      ? THREE.MathUtils.lerp(this.knobTwist, knobTarget, Math.min(1, dt * knobSpeed * 2.2))
      : this.knobTwist + (knobTarget - this.knobTwist) * Math.min(1, dt * knobSpeed * 2.2);

    if (Math.abs(knobTarget - this.knobTwist) < 0.005) {
      this.knobTwist = knobTarget;
    }

    // Trigger brass doorknob click/turn SFX once as the latch releases
    if (desiredDir > 0 && this.openFraction < 0.06 && !this.knobUnlatchPlayed && this.knobTwist > 0.25) {
      this.knobUnlatchPlayed = true;
      this.closeLatchPlayed = false;
      this.audio.playDoorKnob();
    }

    // Wait briefly for knob twist before unlatching from fully closed
    const latchReady = this.openFraction > 0.015 || this.knobTwist > 0.42 || desiredDir < 0;

    // 2. Smoothly swing the door leaf (~1.6 seconds full open/close — weighty yet responsive!)
    const prevOpen = this.openFraction;
    const swingSpeed = 0.62; // fraction per second (~1.6s full open/close)
    let actuallyMovingDir = 0;

    if (desiredDir !== 0 && latchReady) {
      this.openFraction = THREE.MathUtils.clamp(this.openFraction + desiredDir * swingSpeed * dt, 0, 1);
      if (Math.abs(this.openFraction - prevOpen) > 1e-5) {
        actuallyMovingDir = desiredDir;
      }
    }

    // Reset latch flag once fully closed again
    if (this.openFraction <= 0.002) {
      this.openFraction = 0.0;
      this.knobUnlatchPlayed = false;
      if (!this.closeLatchPlayed && prevOpen > 0.002) {
        this.closeLatchPlayed = true;
        this.audio.playDoorLatchShut();
      }
    } else if (this.openFraction > 0.04) {
      this.closeLatchPlayed = false;
    }

    // 3. Drive continuous door open / close creak audio smoothly while moving
    if (actuallyMovingDir !== this.moveDirection) {
      if (actuallyMovingDir === 1) {
        this.audio.startDoorMotion("open");
      } else if (actuallyMovingDir === -1) {
        this.audio.startDoorMotion("close");
      } else {
        this.audio.stopDoorMotion();
      }
      this.moveDirection = actuallyMovingDir;
    }
    this.isMoving = actuallyMovingDir !== 0;

    // 4. Spawn subtle water ripples under the sweeping bottom edge of the door leaf
    this.rippleCooldown = Math.max(0, this.rippleCooldown - dt);
    if (this.isMoving && this.rippleCooldown <= 0 && this.water) {
      const ang = this.openFraction * this.maxOpenAngle;
      // Outer swinging edge sweeps around hinge at (0.512, -0.015) with leaf width ~0.95m
      const rx = 0.512 - Math.cos(ang) * 0.78;
      const rz = -0.015 + Math.sin(ang) * 0.78;
      this.water.spawnRipple(rx, rz, 0.52);
      this.rippleCooldown = 0.42;
    }

    // 5. Apply transforms to exported Blender rig pivots
    if (this.hingePivot) {
      // Smooth slight ease at endpoints for tactile weight
      this.hingePivot.rotation.y = this.baseHingeRotY + this.openFraction * this.maxOpenAngle;
    }
    if (this.handlePivot) {
      this.handlePivot.rotation.z = this.baseKnobRotZ + this.knobTwist * this.maxKnobAngle;
    }

    return {
      inRange: canInteract,
      openFraction: this.openFraction,
      isMoving: this.isMoving,
      keyHint: this.openFraction >= 0.94 ? "E" : "E",
      nextEAction: this.openFraction >= 0.94 ? "Close door" : "Open door",
      canCloseWithQ: this.openFraction > 0.04 && this.openFraction < 0.94,
    };
  }
}
