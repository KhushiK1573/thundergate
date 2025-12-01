from locust import HttpUser, task, between

class ThunderGateUser(HttpUser):
    wait_time = between(0.001, 0.01)  # hammer it
    
    @task
    def hit_api(self):
        self.client.get("/api")
