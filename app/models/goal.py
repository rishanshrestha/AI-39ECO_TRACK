class Goal:
    def __init__(self, user_id, category, title, target_value, current_value, deadline, priority):
        self.user_id = user_id
        self.category = category
        self.title = title
        self.target_value = target_value
        self.current_value = current_value
        self.deadline = deadline
        self.priority = priority