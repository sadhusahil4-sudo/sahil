
import pandas as pd
import openpyxl

print("✅ pandas version:", pd.__version__)
print("✅ openpyxl version:", openpyxl.__version__)

# Create a test Excel file to verify reading/writing
test_data = {
    'name': ['John Doe', 'Jane Smith'],
    'roll_number': ['101', '102'],
    'class_course': ['10th', '12th'],
    'section_semester': ['A', 'B'],
    'parent_name': ['Mr. Doe', 'Mr. Smith'],
    'mobile': ['9876543210', '9876543211'],
    'email': ['john@example.com', 'jane@example.com'],
    'address': ['123 Main St', '456 Oak Ave']
}

df = pd.DataFrame(test_data)
df.to_excel('test_students.xlsx', index=False)
print("\n✅ Test Excel file 'test_students.xlsx' created successfully!")

# Now read it back
df_read = pd.read_excel('test_students.xlsx')
print("\n✅ Successfully read test Excel file!")
print("\n📊 Data preview:")
print(df_read.head())
