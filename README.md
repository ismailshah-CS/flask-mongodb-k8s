# Flask + MongoDB Kubernetes Deployment

A complete, production-ready Kubernetes deployment for a Python Flask REST API backed by an authenticated MongoDB database, running on Minikube with persistent storage, internal DNS service discovery, resource management, and CPU-based Horizontal Pod Autoscaling (HPA).

---

## Table of Contents

- [Project Structure](#project-structure)
- [Overview & Prerequisites](#overview--prerequisites)
- [Cookie Point (Part 1): Benefits of a Python Virtual Environment](#cookie-point-part-1-benefits-of-a-python-virtual-environment)
- [Docker Build & Push Instructions](#docker-build--push-instructions)
- [Minikube Deployment Steps](#minikube-deployment-steps)
- [Verification Commands](#verification-commands)
- [DNS Resolution Explanation](#dns-resolution-explanation)
- [Resource Requests & Limits Explanation](#resource-requests--limits-explanation)
- [Design Choices](#design-choices)
- [Testing Scenarios & Autoscaling Screenshots (Cookie Point)](#testing-scenarios--autoscaling-screenshots-cookie-point)

---

## Project Structure

```text
flask-mongodb-k8s/
├── app.py                     # Flask application with / and /data endpoints
├── requirements.txt           # Compatible Python dependencies (Flask 3, PyMongo 4, Gunicorn)
├── Dockerfile                 # Multi-layer slim Python 3.11 container image
├── .dockerignore              # Excludes local virtualenvs, secrets, and k8s manifests
├── k8s/
│   ├── mongo-secret.yaml      # Credentials and authenticated MONGODB_URI
│   ├── mongo-pv-pvc.yaml      # PersistentVolume and PersistentVolumeClaim for /data/db
│   ├── mongo-service.yaml     # ClusterIP service exposing MongoDB internally on port 27017
│   ├── mongo-statefulset.yaml # MongoDB StatefulSet with authentication & persistent storage
│   ├── flask-deployment.yaml  # Flask Deployment (2 replicas) reading URI from Secret
│   ├── flask-service.yaml     # NodePort service exposing Flask on port 5000
│   └── flask-hpa.yaml         # autoscaling/v2 HPA (2–5 replicas at 70% CPU utilization)
└── README.md
```

---

## Overview & Prerequisites

### Architecture Summary

- **Flask API (`flask-deployment`)**: Runs 2+ replicas behind Gunicorn on port `5000`, exposed to the local host via `flask-service` (`NodePort`).
- **MongoDB (`mongodb-statefulset`)**: Runs with root authentication enabled (`MONGO_INITDB_ROOT_USERNAME` and `MONGO_INITDB_ROOT_PASSWORD`), stores data persistently at `/data/db`, and is reachable **only inside the cluster** via `mongodb-service` (`ClusterIP`).
- **Autoscaling (`flask-hpa`)**: Uses `autoscaling/v2` to scale `flask-deployment` between **2 and 5 replicas** when average CPU utilization exceeds **70%**.

### Prerequisites

Ensure the following tools are installed and available on your `PATH`:

- **Python 3.8+** (Python 3.11 recommended)
- **Docker** (Docker Desktop or Docker Engine)
- **Minikube**
- **kubectl**
- **Minikube `metrics-server` addon** (required for `kubectl top` and HPA CPU metrics)
- **Docker Hub account** (for pushing and pulling the container image)

---

## Cookie Point (Part 1): Benefits of a Python Virtual Environment

Using a Python virtual environment (`python3 -m venv venv`) provides several key benefits:

1. **Dependency Isolation:** Each project gets its own isolated `site-packages` directory, preventing version conflicts between different applications on the same machine (e.g., one project needing `Flask==2.x` while another uses `Flask==3.x`).
2. **Reproducibility:** Running `pip freeze` or maintaining a clean `requirements.txt` inside a virtual environment captures only the packages your project actually needs, ensuring local development matches the Docker container and CI/CD builds.
3. **System Python Protection:** Keeps your OS-level Python installation clean and avoids breaking system utilities that depend on pre-installed Python packages, without requiring `sudo` / administrator privileges to install packages.
4. **Easy Cleanup & Reset:** If dependencies become corrupted or you want to test a fresh install, you can simply delete the `venv/` directory and recreate it in seconds.

---

## Docker Build & Push Instructions

### 1. Build the Docker Image

From inside the `flask-mongodb-k8s/` directory:

```bash
docker build -t iamismailshah/flask-mongodb-app:latest .
```

### 2. Log In to Docker Hub

```bash
docker login
```

### 3. Push the Image to Docker Hub

```bash
docker push iamismailshah/flask-mongodb-app:latest
```

### 4. Verify the Deployment Manifest Image

`k8s/flask-deployment.yaml` is already configured to pull this image:

```yaml
image: iamismailshah/flask-mongodb-app:latest
```

> **Tip (Local Testing without Pushing):** If you prefer not to push to Docker Hub during local development, you can load the local image directly into Minikube:
> ```bash
> minikube image load iamismailshah/flask-mongodb-app:latest
> ```
> Because `k8s/flask-deployment.yaml` sets `imagePullPolicy: IfNotPresent`, Kubernetes will use the pre-loaded local image.

---

## Minikube Deployment Steps

Run all commands in order from the `flask-mongodb-k8s/` directory.

### 1. Start Minikube

```bash
minikube start --cpus=2 --memory=4096
```

### 2. Enable the Metrics Server Addon (Required for HPA)

```bash
minikube addons enable metrics-server
```

Verify `metrics-server` is running before testing autoscaling:

```bash
kubectl get deployment metrics-server -n kube-system
```

### 3. Apply Kubernetes Manifests

Apply the manifests in dependency order (or apply the entire `k8s/` directory):

```bash
kubectl apply -f k8s/mongo-secret.yaml
kubectl apply -f k8s/mongo-pv-pvc.yaml
kubectl apply -f k8s/mongo-service.yaml
kubectl apply -f k8s/mongo-statefulset.yaml
kubectl apply -f k8s/flask-deployment.yaml
kubectl apply -f k8s/flask-service.yaml
kubectl apply -f k8s/flask-hpa.yaml
```

*(Alternatively, `kubectl apply -f k8s/` applies all manifests at once.)*

### 4. Verify All Resources

Wait until all pods reach `Running` and `READY` (`1/1` for MongoDB, `1/1` for each Flask pod):

```bash
kubectl get pods -w
```

Check all created Kubernetes objects:

```bash
kubectl get pv,pvc
kubectl get svc
kubectl get statefulset,deployment
kubectl get hpa
```

Expected status:
- `mongo-pv` and `mongo-pvc` show `Bound`
- `mongodb-statefulset-0` shows `1/1 Running`
- `flask-deployment-*` shows 2 pods `1/1 Running`
- `mongodb-service` has type `ClusterIP` (no external IP)
- `flask-service` has type `NodePort` on port `5000:30007/TCP`
- `flask-hpa` shows CPU utilization targets (once `metrics-server` finishes its initial scrape, ~30–60s)

### 5. Access the Flask Application from Your Local Machine

```bash
minikube service flask-service --url
```

Copy the URL printed by Minikube (for example, `http://127.0.0.1:54321` or `http://192.168.49.2:30007`) and export it as `APP_URL` for easy testing:

```bash
export APP_URL=$(minikube service flask-service --url)
```

*(On Windows PowerShell: `$APP_URL = minikube service flask-service --url`)*

---

## Verification Commands

Replace `$APP_URL` with the URL returned by `minikube service flask-service --url`.

### 1. Test `GET /`

```bash
curl $APP_URL/
```

Expected output:

```text
Welcome to the Flask app! The current time is: 2026-12-24 13:05:12.123456
```

### 2. Test `POST /data`

```bash
curl -X POST -H "Content-Type: application/json" \
  -d '{"sampleKey": "sampleValue", "source": "minikube"}' \
  $APP_URL/data
```

Expected output (`201 Created`):

```json
{"status": "Data inserted"}
```

### 3. Test `GET /data`

```bash
curl $APP_URL/data
```

Expected output (`200 OK`):

```json
[{"sampleKey": "sampleValue", "source": "minikube"}]
```

### 4. Test Error Handling for Invalid/Missing JSON

```bash
curl -i -X POST $APP_URL/data
```

Expected output (`400 Bad Request`):

```json
{"error": "Invalid or missing JSON object payload"}
```

---

## DNS Resolution Explanation

Inside a Kubernetes cluster, **CoreDNS** (running in the `kube-system` namespace) acts as the internal cluster DNS server and watches the Kubernetes API for Service and Endpoint changes.

1. **Service Registration:** When `k8s/mongo-service.yaml` creates the `ClusterIP` Service named `mongodb-service` in the `default` namespace, Kubernetes assigns it a stable virtual IP (e.g., `10.96.x.x`) and CoreDNS automatically creates a DNS `A` record:
   ```text
   mongodb-service.default.svc.cluster.local  ->  <ClusterIP>
   ```
2. **Pod `/etc/resolv.conf` Search Domains:** Every pod (including the Flask pods) is configured by the kubelet with `nameserver <kube-dns-IP>` and search domains:
   ```text
   search default.svc.cluster.local svc.cluster.local cluster.local
   ```
3. **Resolution Flow from Flask to MongoDB:**
   - Flask reads `MONGODB_URI` from `mongo-secret`:
     ```text
     mongodb://admin:secretpassword123@mongodb-service:27017/flask_db?authSource=admin
     ```
   - When PyMongo resolves the hostname `mongodb-service`, the pod's DNS resolver appends the namespace search domain and queries CoreDNS for `mongodb-service.default.svc.cluster.local`.
   - CoreDNS returns the `ClusterIP` of `mongodb-service`.
   - `kube-proxy` (via iptables/IPVS rules on the node) intercepts traffic sent to that `ClusterIP:27017` and forwards it to the healthy `mongodb-statefulset-0` pod IP.
4. **Why Use the Service Name Instead of a Pod IP?**
   - Pod IPs are **ephemeral**—if `mongodb-statefulset-0` restarts or is rescheduled, its pod IP changes.
   - A Service name + `ClusterIP` remains **constant** across pod restarts and decouples the Flask application from underlying pod lifecycle changes.

---

## Resource Requests & Limits Explanation

Both `k8s/flask-deployment.yaml` and `k8s/mongo-statefulset.yaml` define explicit CPU and memory requests and limits:

```yaml
resources:
  requests:
    cpu: "200m"
    memory: "250Mi"
  limits:
    cpu: "500m"
    memory: "500Mi"
```

*(Note: Kubernetes expects millicores such as `200m`/`500m` and binary mebibytes such as `250Mi`/`500Mi` rather than non-standard notations like `0.2cpu` or `250M`.)*

- **Resource Requests (`200m` CPU, `250Mi` RAM):**
  - **Scheduling Guarantee:** The Kubernetes scheduler (`kube-scheduler`) only places a pod on a node that has at least `200m` of unallocated CPU and `250Mi` of unallocated memory available.
  - **HPA Baseline:** The Horizontal Pod Autoscaler calculates CPU utilization **as a percentage of the pod's CPU request** (`currentCPU / requestedCPU`). With a `200m` request and a `70%` target, the HPA begins scaling out when average pod CPU usage exceeds `140m`. Without a CPU `request`, CPU-based HPA cannot compute utilization and fails to scale.
- **Resource Limits (`500m` CPU, `500Mi` RAM):**
  - **Noisy-Neighbor Protection (CPU Throttling):** If a pod experiences a traffic spike or infinite loop, Linux cgroups throttle its CPU usage at `500m` (0.5 vCPU) so it cannot starve MongoDB or other cluster workloads.
  - **Memory Protection (OOMKill):** If a container exceeds `500Mi` of RAM (e.g., due to a memory leak or oversized payload), the kernel OOM-kills that container rather than letting it exhaust node RAM and crash the entire Kubernetes node.

---

## Design Choices

| Component | Choice Made | Alternatives Considered | Why This Choice Was Made |
| :--- | :--- | :--- | :--- |
| **MongoDB Workload** | **StatefulSet** (`mongodb-statefulset`) | Deployment | StatefulSets provide stable pod identities (`mongodb-statefulset-0`), ordered startup/shutdown, and predictable attachment to persistent storage, preventing split-brain or concurrent multi-pod corruption on `/data/db`. |
| **MongoDB Storage** | **Explicit PV + PVC** (`mongo-pv-pvc.yaml`, `storageClassName: manual`) | `volumeClaimTemplates` inside StatefulSet, or `emptyDir` | An explicit PV + PVC binds cleanly to `/mnt/data/mongodb` on Minikube without competing with dynamic provisioners, while fulfilling the explicit PV/PVC requirement. In multi-replica production clusters, `volumeClaimTemplates` inside the StatefulSet would automatically provision one dedicated PVC per replica (`mongo-storage-mongodb-statefulset-0`, `-1`, etc.). `emptyDir` was rejected because data would be lost on pod restart. |
| **MongoDB Service** | **ClusterIP** (`mongodb-service`) | NodePort, LoadBalancer, Headless (`clusterIP: None`) | `ClusterIP` strictly isolates MongoDB inside the cluster so external clients cannot reach port `27017` directly. For a single-instance MongoDB, a standard `ClusterIP` gives a single stable virtual IP; a headless service (`clusterIP: None`) would be chosen if deploying a multi-node MongoDB Replica Set so drivers can discover individual peers (`mongodb-statefulset-0.mongodb-service`). |
| **Flask Service** | **NodePort** (`flask-service`, port `30007`) | ClusterIP, LoadBalancer, Ingress | `NodePort` exposes the app inside the cluster (`flask-service:5000`) and externally on Minikube via `minikube service flask-service --url` without needing an external cloud load balancer or separate `minikube tunnel` process. |
| **Credentials** | **Kubernetes Secret** (`mongo-secret`) | Plaintext `env` values in Deployment YAML or ConfigMap | Secrets keep database credentials (`MONGO_INITDB_ROOT_USERNAME`, `MONGO_INITDB_ROOT_PASSWORD`, `MONGODB_URI`) decoupled from pod specs, avoid committing plaintext credentials inside workload definitions, and support RBAC/encryption-at-rest policies. |
| **WSGI Server** | **Gunicorn** (`gunicorn -w 2 -b 0.0.0.0:5000 app:app`) | Flask built-in `app.run()` dev server | Flask's built-in server is single-process and intended only for local debugging. Gunicorn runs multiple worker processes safely in containers, handles concurrent requests reliably, and responds cleanly to `SIGTERM` during rolling updates and HPA scale-down events. |

---

## Testing Scenarios & Autoscaling Screenshots (Cookie Point)

### Scenario 1: Database Persistence Across Pod Restarts

Verify that data written via `POST /data` survives MongoDB pod deletion:

```bash
# 1. Insert a test document
curl -X POST -H "Content-Type: application/json" \
  -d '{"persistenceTest": "beforeRestart"}' \
  $APP_URL/data

# 2. Delete the MongoDB pod (StatefulSet will automatically recreate it)
kubectl delete pod mongodb-statefulset-0

# 3. Wait for mongodb-statefulset-0 to become Ready again
kubectl wait --for=condition=ready pod/mongodb-statefulset-0 --timeout=120s

# 4. Verify the document is still returned from /data
curl $APP_URL/data
```

### Scenario 2: Load Testing & HPA Autoscaling

#### Step 1: Open Two Watch Terminals

In **Terminal 1**, watch the HPA status:

```bash
kubectl get hpa -w
```

In **Terminal 2**, watch the Flask pods scale up and down:

```bash
kubectl get pods -l app=flask-app -w
```

#### Step 2: Generate High CPU Traffic Using `busybox`

In **Terminal 3**, launch a temporary `busybox` pod inside the cluster that continuously sends HTTP requests to `http://flask-service:5000/` to push CPU utilization above **70%** (`>140m` per pod):

```bash
kubectl run -i --tty load-generator --rm --image=busybox:1.28 --restart=Never -- /bin/sh -c "while sleep 0.01; do wget -q -O- http://flask-service:5000/ > /dev/null; done"
```

*(If a single `busybox` loop does not push CPU above 70%, run 2–3 concurrent `wget` loops in the same command: `while true; do wget -q -O- http://flask-service:5000/ > /dev/null & wget -q -O- http://flask-service:5000/ > /dev/null; sleep 0.01; done`.)*

#### Step 3: Observe Scale-Up & Scale-Down

- Within 1–2 minutes, `kubectl get hpa -w` will show `TARGETS` exceeding `70%` (e.g., `120%/70%`) and `REPLICAS` increasing from `2` up to `5`.
- `kubectl get pods -w` will show new `flask-deployment-*` pods transitioning through `Pending` -> `ContainerCreating` -> `Running`.
- Press `Ctrl+C` in Terminal 3 to stop the `busybox` load generator. After the HPA stabilization window (~5 minutes by default), `flask-deployment` scales back down to `2` replicas.

#### Troubleshooting Common Issues During Testing

- **`<unknown>/70%` in `kubectl get hpa`:** Ensure `metrics-server` is enabled (`minikube addons enable metrics-server`), wait ~60 seconds for the first metrics scrape, and confirm `flask-deployment.yaml` defines `resources.requests.cpu`.
- **HPA stays at 2 replicas during load test:** Check `kubectl top pods` to verify actual CPU usage. Because Gunicorn runs 2 workers (`-w 2`), increasing concurrent `wget` calls in the `busybox` loop drives CPU above the `140m` (70% of `200m`) threshold.
- **MongoDB authentication failure:** If you previously ran MongoDB on `/mnt/data/mongodb` without authentication, `MONGO_INITDB_ROOT_USERNAME`/`PASSWORD` only initializes on an empty `/data/db` directory. Clear `/mnt/data/mongodb` on the Minikube node (`minikube ssh "sudo rm -rf /mnt/data/mongodb/*"`) and restart `mongodb-statefulset-0`.

### Observed Test Results (Minikube Verification)

1. **API & Persistence Verification:**
   - `GET /` returned `Welcome to the Flask app! The current time is: 2026-12-24 08:47:11.496792`.
   - `POST /data` with `{"sampleKey":"sampleValue"}` returned `{"status":"Data inserted"}`.
   - `GET /data` returned `[{"sampleKey":"sampleValue"}]`.
   - After deleting `mongodb-statefulset-0` (`kubectl delete pod mongodb-statefulset-0`) and waiting for it to reach `Ready`, `GET /data` still returned `[{"sampleKey":"sampleValue"}]`, confirming persistent storage via `mongo-pv` and `mongo-pvc`.

2. **Autoscaling (`flask-hpa`) Under Load:**
   - **Issue encountered & resolution:** A single `busybox` loop hitting `/` only drove Flask pods to `32%/70%` CPU (`~65m` per pod). Adding a second `busybox` pod (`load-generator-2`) running 6 concurrent `wget` loops against `http://flask-service:5000/data` pushed CPU utilization past the `70%` (`140m`) threshold.
   - **Observed HPA progression (`kubectl get hpa -w`):**
     ```text
     NAME        REFERENCE                     TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
     flask-hpa   Deployment/flask-deployment   cpu: 1%/70%     2         5         2          14m
     flask-hpa   Deployment/flask-deployment   cpu: 4%/70%     2         5         2          15m
     flask-hpa   Deployment/flask-deployment   cpu: 32%/70%    2         5         2          16m
     flask-hpa   Deployment/flask-deployment   cpu: 51%/70%    2         5         2          19m
     flask-hpa   Deployment/flask-deployment   cpu: 156%/70%   2         5         2          20m
     flask-hpa   Deployment/flask-deployment   cpu: 156%/70%   2         5         4          21m
     flask-hpa   Deployment/flask-deployment   cpu: 156%/70%   2         5         5          21m
     ```
   - All 5 replicas (`deployment.apps/flask-deployment` `5/5`) reached `1/1 Running` (`cpu: 103%/70%` once load distributed across all 5 pods).

### Screenshots

#### 1. Pods, Services, PV/PVC & HPA State
![Initial Cluster Resources](screenshots/cluster-resources.png)

#### 2. HPA Scaling Under Load (`kubectl get hpa -w`)
![HPA Scaling](screenshots/hpa-scaling.png)

#### 3. API Verification & MongoDB Persistence (`GET /`, `POST /data`, `GET /data`)
![API Verification](screenshots/api-verification.png)
