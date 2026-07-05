
import pandas as pd

test_data = {
    'name': ['John Doe', 'Jane Smith', 'Raj Patel'],
    'roll_number': ['101', '102', '103'],
    'admission_no': ['ADM001', 'ADM002', 'ADM003'],
    'class_name': ['10th', '12th Science', 'BCA'],
    'course_name': ['', '', 'Bachelor of Computer Applications'],
    'section': ['A', 'B', 'Section 1'],
    'semester': ['', '', 'Semester 3'],
    'parent_name': ['Mr. Doe', 'Mr. Smith', 'Mr. Patel'],
    'mobile': ['9876543210', '9876543211', '9876543212'],
    'email': ['john@example.com', 'jane@example.com', 'raj@example.com'],
    'address': ['123 Main St, City', '456 Oak Ave, Town', '789 Pine Rd, Village']
}

df = pd.DataFrame(test_data)
df.to_excel('fees_payment_app/sample_students.xlsx', index=False)
print("Updated sample Excel file created successfully at fees_payment_app/sample_students.xlsx")
