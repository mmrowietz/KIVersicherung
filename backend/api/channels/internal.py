ROUTES = {(method, resource): resource for resource in
          ("modules", "processes", "applications", "policies", "customers", "products", "law-compliance-reporting")
          for method in ("GET", "POST")}
