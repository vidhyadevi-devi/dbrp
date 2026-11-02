
from pandas import *
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    ConfusionMatrixDisplay,
    classification_report
)
from matplotlib.pyplot import *
import joblib

# Read the dataset
data = read_csv("work_from_home_burnout_dataset.csv")

print("First five rows:")
print(data.head())

# Convert day type into numbers
# Weekday = 0, Weekend = 1
data["day_type"] = data["day_type"].map({
    "Weekday": 0,
    "Weekend": 1
})

# Select input columns
x = data[
    [
        "day_type",
        "work_hours",
        "screen_time_hours",
        "meetings_count",
        "breaks_taken",
        "after_hours_work",
        "sleep_hours",
        "task_completion_rate"
    ]
]

# Select target column
y = data["burnout_risk"]

# Split training and testing data
x_train, x_test, y_train, y_test = train_test_split(
    x,
    y,
    test_size=0.2,
    random_state=42,
    stratify=y
)

# Create Random Forest model
rf = RandomForestClassifier(
    n_estimators=100,
    random_state=42,
    class_weight="balanced"
)

# Train the model
rf.fit(x_train, y_train)

# Predict test data
y_predict = rf.predict(x_test)

# Display accuracy
print("\nModel Accuracy:")
print(accuracy_score(y_test, y_predict) * 100)

# Display classification report
print("\nClassification Report:")
print(classification_report(y_test, y_predict, zero_division=0))

# Enter new developer details
new_developer = DataFrame(
    [[0, 9, 8, 5, 2, 1, 5, 70]],
    columns=x.columns
)

# Predict burnout risk
prediction = rf.predict(new_developer)

print("\nDeveloper Burnout Prediction:")
print("Burnout Risk:", prediction[0])

# Confusion matrix
cm = confusion_matrix(
    y_test,
    y_predict,
    labels=["Low", "Medium", "High"]
)

print("\nConfusion Matrix:")
print(cm)

d = ConfusionMatrixDisplay(
    confusion_matrix=cm,
    display_labels=["Low", "Medium", "High"]
)

d.plot(cmap="Purples", values_format="d")
title("Confusion Matrix for Burnout Risk Prediction")
show()

# Save the trained model
joblib.dump(rf, "burnout_model.pkl")

print("\nModel saved successfully!")
