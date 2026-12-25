from app.browser import inspector_backend


class DrivenInspector(inspector_backend.InspectorWorker):
    def process(self, command, payload):
        if command != "windows" or not isinstance(payload, dict):
            return super().process(command, payload)
        page = self.web.web.active()
        for kind, locator, value in payload["user"]:
            target = page.locator(locator)
            if kind == "type":
                target.click()
                page.keyboard.type(value, delay=15)
            else:
                target.click()
                page.wait_for_load_state()
        return []


if __name__ == "__main__":
    inspector_backend.InspectorWorker = DrivenInspector
    inspector_backend.main()
