# Kubernetes Deployment & Methodology

This project is split into three Kubernetes workloads matching its runtime responsibilities:

| Component | Workload Type | Port | Purpose |
|---|---|---|---|
| `techdebt-dashboard` | `Deployment` (2 replicas) | `80 -> 8080` | Serves the static research dashboard (`reports/requests_dashboard.html`) with a read-only root filesystem. |
| `techdebt-live` | `Deployment` (1 replica, `Recreate`) | `80 -> 8600` | Runs `run_live.py --host 0.0.0.0 --port 8600` for on-demand repo cloning, static analysis, RAG, and LLM review. Uses a `PersistentVolumeClaim` (`techdebt-cache-pvc`) for `data/llm_cache` and HuggingFace model weights. |
| `techdebt-pipeline` | `Job` (`k8s/jobs/pipeline-reports-job.yaml`) | — | Runs batch report generation (`run_pipeline.py --reports-only`) on demand. |

## Prerequisites

- Docker Desktop (with Kubernetes enabled), `minikube`, or `kind`
- `kubectl` (with built-in Kustomize)

## 1. Build the container images

From the repository root:

```powershell
docker build --target dashboard -t techdebt-dashboard:latest .
docker build --target live -t techdebt-live:latest .
docker build --target pipeline -t techdebt-pipeline:latest .
```

*(If using `kind`, load the images into your cluster with `kind load docker-image techdebt-dashboard:latest techdebt-live:latest techdebt-pipeline:latest`. If using `minikube`, run `minikube docker-env` before building.)*

## 2. Deploy to Kubernetes

Apply the Kustomize bundle:

```powershell
kubectl apply -k k8s/
```

Create the API-key secret from your git-ignored `.env` file (optional — needed only for LLM-backed live analysis):

```powershell
kubectl create secret generic techdebt-secrets --from-env-file=.env -n techdebt --dry-run=client -o yaml | kubectl apply -f -
kubectl rollout restart deployment/techdebt-live -n techdebt
```

Verify that all pods are running:

```powershell
kubectl get all -n techdebt
```

## 3. Access the applications

Use port-forwarding to access the services locally:

```powershell
# Research Dashboard -> http://127.0.0.1:8080/requests_dashboard.html
kubectl port-forward -n techdebt svc/techdebt-dashboard 8080:80

# Live Analysis Server -> http://127.0.0.1:8600/
kubectl port-forward -n techdebt svc/techdebt-live 8600:80
```

## 4. Run the batch pipeline Job

```powershell
kubectl create -f k8s/jobs/pipeline-reports-job.yaml
kubectl get jobs -n techdebt
kubectl logs -n techdebt -l app.kubernetes.io/name=techdebt-pipeline -f
```

## 5. Clean up

```powershell
kubectl delete -k k8s/
```
