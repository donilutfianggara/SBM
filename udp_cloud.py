import socket
import time
import numpy as np
import matplotlib.pyplot as plt

# ─── UDP Setup ───────────────────────────────────────────
ESP_IP   = "10.213.49.89"   # ⬅️ ESP8266 IP from Serial Monitor
ESP_PORT = 4211

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", 4210))
sock.settimeout(10)

# ─── Particle Filter ─────────────────────────────────────
NUM_PARTICLES = 1000
PROCESS_NOISE = 0.1    # how much state can change each step
MEASURE_NOISE = 0.5    # how noisy the sensor is (tune this)

def init_particles(initial_value):
    particles = np.random.normal(initial_value, PROCESS_NOISE, NUM_PARTICLES)
    weights   = np.ones(NUM_PARTICLES) / NUM_PARTICLES
    return particles, weights

def predict(particles):
    """ Add process noise to particles """
    particles += np.random.normal(0, PROCESS_NOISE, NUM_PARTICLES)
    return particles

def update(particles, weights, measurement):
    """ Update weights based on measurement likelihood """
    likelihood = np.exp(-0.5 * ((particles - measurement) / MEASURE_NOISE) ** 2)
    likelihood /= (MEASURE_NOISE * np.sqrt(2 * np.pi))
    weights *= likelihood
    weights += 1e-10   # avoid zero weights
    weights /= np.sum(weights)
    return weights

def resample(particles, weights):
    """ Systematic resampling """
    indices = np.random.choice(NUM_PARTICLES, NUM_PARTICLES, p=weights)
    particles = particles[indices]
    weights   = np.ones(NUM_PARTICLES) / NUM_PARTICLES
    return particles, weights

def effective_particles(weights):
    """ Check if resampling is needed """
    return 1.0 / np.sum(weights ** 2)

def particle_filter(measurements):
    estimates = []
    particles, weights = init_particles(measurements[0])

    for z in measurements:
        # Predict
        particles = predict(particles)
        # Update
        weights = update(particles, weights, z)
        # Resample if needed
        if effective_particles(weights) < NUM_PARTICLES / 2:
            particles, weights = resample(particles, weights)
        # Estimate (weighted mean)
        estimate = np.average(particles, weights=weights)
        estimates.append(estimate)

    return np.array(estimates)

# ─── Collect Data from ESP8266 ───────────────────────────
print("Sending START command...")
sock.sendto("START".encode(), (ESP_IP, ESP_PORT))

timestamps = []
ax_raw     = []

print("Collecting data for 5 seconds...")

while True:
    try:
        data, addr = sock.recvfrom(1024)
        raw = data.decode()

        if raw == "END":
            print(f"Collection complete! {len(timestamps)} samples received.")
            break

        t, ax = raw.split(",")
        timestamps.append(float(t) / 1000)
        ax_raw.append(float(ax))
        print(f"t={float(t)/1000:.2f}s  ax={float(ax):.4f} m/s²")

    except socket.timeout:
        print("Timeout!")
        break

sock.close()

# ─── Apply Particle Filter ───────────────────────────────
if len(ax_raw) == 0:
    print("No data received!")
    exit()

ax_raw = np.array(ax_raw)

print(f"\nApplying Particle Filter ({NUM_PARTICLES} particles)...")
t_start   = time.perf_counter()
ax_filtered = particle_filter(ax_raw)
t_end     = time.perf_counter()

processing_time = (t_end - t_start) * 1000  # ms
print(f"Processing time : {processing_time:.2f} ms")
print(f"Samples         : {len(ax_raw)}")
print(f"Time per sample : {processing_time / len(ax_raw):.4f} ms")

# ─── Plot ────────────────────────────────────────────────
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8))

# Top plot: raw vs filtered
ax1.plot(timestamps, ax_raw,      color="tomato",     linewidth=1.0,
         alpha=0.7, label="Raw")
ax1.plot(timestamps, ax_filtered, color="royalblue",  linewidth=2.0,
         label=f"Particle Filter ({NUM_PARTICLES} particles)")
ax1.set_title("MPU6050 Accelerometer X — Raw vs Particle Filter")
ax1.set_xlabel("Time (s)")
ax1.set_ylabel("Acceleration (m/s²)")
ax1.legend()
ax1.grid(True)

# Bottom plot: residual (noise removed)
residual = ax_raw - ax_filtered
ax2.plot(timestamps, residual, color="gray", linewidth=1.0, label="Residual (Raw - Filtered)")
ax2.axhline(0, color="black", linewidth=0.8, linestyle="--")
ax2.set_title("Residual (Noise Removed by Filter)")
ax2.set_xlabel("Time (s)")
ax2.set_ylabel("Acceleration (m/s²)")
ax2.legend()
ax2.grid(True)

# Add processing time annotation
fig.text(0.99, 0.01,
         f"Processing time: {processing_time:.2f} ms  |  "
         f"Samples: {len(ax_raw)}  |  "
         f"Per sample: {processing_time/len(ax_raw):.4f} ms",
         ha="right", va="bottom", fontsize=9, color="dimgray")

plt.tight_layout()
plt.savefig("particle_filter_result.png", dpi=150)
plt.show()
print("Plot saved as particle_filter_result.png")
