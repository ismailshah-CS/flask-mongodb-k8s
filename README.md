# Flask + MongoDB on Kubernetes (Minikube)

Kubernetes deployment for a Flask REST API backed by an authenticated MongoDB database, running on Minikube with persistent storage, internal CoreDNS service discovery, resource limits, and CPU-based Horizontal Pod Autoscaling (2–5 replicas).

## Project Files

```text
flask-mongodb-k8s/
├── app.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── k8s/
│   ├── mongo-secret.yaml       # MongoDB root credentials & MONGODB_URI
│   ├── mongo-pv-pvc.yaml       # PersistentVolume & PersistentVolumeClaim (/data/db)
│   ├── mongo-service.yaml      # ClusterIP service (internal-only access on 27017)
│   ├── mongo-statefulset.yaml  # Authenticated MongoDB StatefulSet
│   ├── flask-deployment.yaml   # Flask Deployment (2 replicas, Gunicorn on 5000)
│   ├── flask-service.yaml      # NodePort service exposing Flask on port 5000
│   └── flask-hpa.yaml          # autoscaling/v2 HPA (2-5 pods, 70% CPU target)
├── screenshots/
│   ├── cluster-resources.png
│   ├── hpa-scaling.png
│   └── api-verification.png
└── README.md
```

## Prerequisites

- Python 3.8+ (built with Python 3.11 in Docker)
- Docker Desktop / Docker Engine and a Docker Hub account
- Minikube and `kubectl`
- Minikube `metrics-server` addon (for `kubectl top` and HPA)

## Why Use a Python Virtual Environment? (Part 1)

Using `python -m venv venv` isolates project dependencies in a local folder instead of installing them globally:
- Prevents version conflicts across different Python projects (for example, Flask 2.x vs Flask 3.x).
- Keeps `requirements.txt` clean with only the packages this app actually uses, matching what Docker installs.
- Avoids modifying the system Python installation or needing admin/sudo permissions.
- Easy to delete and recreate if packages break.

## Build and Push the Docker Image

From `flask-mongodb-k8s/`:

```bash
docker build -t iamismailshah/flask-mongodb-app:latest .
docker login
docker push iamismailshah/flask-mongodb-app:latest
```

`k8s/flask-deployment.yaml` references `iamismailshah/flask-mongodb-app:latest` with `imagePullPolicy: IfNotPresent`. (For offline local testing without pushing, you can also run `minikube image load iamismailshah/flask-mongodb-app:latest`.)

## Deploy on Minikube

1. Start Minikube and enable `metrics-server` (needed for HPA):

   ```bash
   minikube start --driver=docker --cpus=2 --memory=4096
   minikube addons enable metrics-server
   ```

2. Apply the manifests:

   ```bash
   kubectl apply -f k8s/mongo-secret.yaml
   kubectl apply -f k8s/mongo-pv-pvc.yaml
   kubectl apply -f k8s/mongo-service.yaml
   kubectl apply -f k8s/mongo-statefulset.yaml
   kubectl apply -f k8s/flask-deployment.yaml
   kubectl apply -f k8s/flask-service.yaml
   kubectl apply -f k8s/flask-hpa.yaml
   ```

   *(Or `kubectl apply -f k8s/`.)*

3. Check that everything is healthy:

   ```bash
   kubectl get pv,pvc,svc,statefulset,deployment,hpa
   ```

   Verify `mongo-pvc` is `Bound`, `mongodb-statefulset` is `1/1`, `flask-deployment` is `2/2`, `mongodb-service` is `ClusterIP`, and `flask-service` is `NodePort` (`5000:30007/TCP`).

4. Expose the Flask service locally:

   ```bash
   minikube service flask-service --url
   ```

   On Windows with the Docker driver, keep that terminal open — it prints a local tunnel URL (for example, `http://127.0.0.1:63921`).

## Verify the API

Using the URL returned by `minikube service flask-service --url` (example on Windows PowerShell with `curl.exe`):

```powershell
# Welcome route
curl.exe http://127.0.0.1:63921/

# Insert a document
curl.exe -X POST -H "Content-Type: application/json" -d '{\"sampleKey\":\"sampleValue\"}' http://127.0.0.1:63921/data

# Read stored documents
curl.exe http://127.0.0.1:63921/data
```

On Linux/macOS bash, use `curl` with single-quoted JSON: `-d '{"sampleKey":"sampleValue"}'`. Invalid or missing JSON bodies on `POST /data` return `400 Bad Request` instead of crashing.

## How DNS Resolution Works

Kubernetes runs **CoreDNS** in `kube-system` to handle service discovery inside the cluster:

1. Creating `mongodb-service` (`ClusterIP`) in the `default` namespace assigns it a stable virtual IP (`10.96.91.159` in my run) and registers `mongodb-service.default.svc.cluster.local` in CoreDNS.
2. Every pod's `/etc/resolv.conf` includes `search default.svc.cluster.local svc.cluster.local cluster.local`.
3. Flask reads `MONGODB_URI` from `mongo-secret`:
   ```text
   mongodb://admin:secretpassword123@mongodb-service:27017/flask_db?authSource=admin
   ```
4. When `pymongo` connects to `mongodb-service`, CoreDNS resolves it to the `ClusterIP`, and `kube-proxy` routes port `27017` traffic to `mongodb-statefulset-0`.

Using the service name instead of a pod IP matters because pod IPs change whenever a pod restarts or gets rescheduled, whereas the Service name and ClusterIP stay fixed.

## Resource Requests and Limits

Both `flask-deployment` and `mongodb-statefulset` set:

```yaml
resources:
  requests:
    cpu: "200m"
    memory: "250Mi"
  limits:
    cpu: "500m"
    memory: "500Mi"
```

*(Kubernetes expects `200m`/`500m` for CPU millicores and `250Mi`/`500Mi` for mebibytes rather than `0.2cpu` or `250M`.)*

- **Requests (`200m` CPU, `250Mi` memory):** Tell the scheduler the minimum resources a node must have free before placing the pod. HPA also calculates CPU percentage against `requests.cpu` — so `70%` of `200m` means scaling starts once average pod CPU passes `140m`.
- **Limits (`500m` CPU, `500Mi` memory):** Cap how much a container can consume. CPU above `500m` gets throttled by cgroups, and memory above `500Mi` triggers an OOMKill on that container so one runaway pod cannot starve MongoDB or crash the node.

## Design Choices

- **StatefulSet vs Deployment for MongoDB:** Chose `StatefulSet` (`replicas: 1`) so MongoDB has a predictable pod name (`mongodb-statefulset-0`) and stable volume attachment. A `Deployment` could start overlapping pods during rollouts and risk corrupting `/data/db`.
- **Explicit PV + PVC vs `volumeClaimTemplates`:** Used `k8s/mongo-pv-pvc.yaml` with `storageClassName: manual` bound to `/mnt/data/mongodb` on the Minikube node so it satisfies the explicit PV/PVC setup without clashing with Minikube's default dynamic provisioner (`standard`). For a multi-node replica set in production, `volumeClaimTemplates` inside the StatefulSet would be better since it provisions one PVC per replica automatically. `emptyDir` was avoided because data would vanish when the pod restarts.
- **ClusterIP vs NodePort for MongoDB:** Used `ClusterIP` (`mongodb-service`) so port `27017` is only reachable inside the cluster. A `NodePort` or `LoadBalancer` would expose the database externally. (A headless service `clusterIP: None` would only be needed for a multi-member MongoDB replica set.)
- **NodePort for Flask:** Used `NodePort` (`nodePort: 30007`) so `flask-service` works both internally on port `5000` and from the host via `minikube service flask-service --url`, without requiring a cloud load balancer or separate ingress controller.
- **Kubernetes Secret vs plain env vars:** Stored MongoDB credentials and `MONGODB_URI` in `mongo-secret` instead of hardcoding them in Deployment/StatefulSet manifests.
- **Gunicorn vs Flask dev server:** Ran `gunicorn -w 2 -b 0.0.0.0:5000 app:app` in the container instead of `python app.py`, since Flask's built-in server is single-process and not meant for concurrent traffic.

## Testing Scenarios & Results

### 1. Database Persistence Test

Inserted `{"sampleKey":"sampleValue"}` via `POST /data`, deleted the MongoDB pod, waited for the StatefulSet to recreate it, and queried `/data` again:

```powershell
kubectl delete pod mongodb-statefulset-0
kubectl wait --for=condition=ready pod/mongodb-statefulset-0 --timeout=120s
curl.exe http://127.0.0.1:63921/data
```

Result: `GET /data` still returned `[{"sampleKey":"sampleValue"}]` after `mongodb-statefulset-0` came back up, confirming persistence on `mongo-pv` / `mongo-pvc`.

### 2. HPA Load Test (Simulating Traffic)

Watched HPA and pods in two terminals:

```powershell
kubectl get hpa -w
kubectl get pods -l app=flask-app -w
```

Generated cluster-internal load with `busybox`:

```powershell
kubectl run -i --tty load-generator --rm --image=busybox:1.28 --restart=Never -- /bin/sh -c "while true; do wget -q -O- http://flask-service:5000/ > /dev/null & wget -q -O- http://flask-service:5000/ > /dev/null; sleep 0.01; done"
```

**Issue encountered:** A single `busybox` pod hitting `/` only pushed the two Flask pods to `32%/70%` CPU (`~65m` each), while the load-generator itself used `~305m` spawning `wget`. Adding a second pod hitting `/data` (which exercises PyMongo + JSON serialization) pushed CPU well past `70%`:

```powershell
kubectl run load-generator-2 --image=busybox:1.28 --restart=Never -- /bin/sh -c "for i in 1 2 3 4 5 6; do (while true; do wget -q -O- http://flask-service:5000/data > /dev/null; done) & done; wait"
```

**Observed HPA progression (`kubectl get hpa -w`):**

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

All 5 replicas reached `1/1 Running` (`deployment.apps/flask-deployment 5/5`, settling around `70%/70%`–`103%/70%` once traffic spread across all 5 pods). Afterward, cleaned up the load pods with `kubectl delete pod load-generator load-generator-2 --ignore-not-found`.

### Screenshots

**API verification & MongoDB pod deletion persistence test:**  
![API Verification](screenshots/api-verification.png)

**HPA autoscaling under load (`2 -> 4 -> 5` replicas):**  
![HPA Scaling](screenshots/hpa-scaling.png)

**Pod rollout transitions & cluster resources (`pv`, `pvc`, `svc`, `statefulset`, `deployment`, `hpa`):**  
![Cluster Resources](screenshots/cluster-resources.png)
