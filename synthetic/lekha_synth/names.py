"""Small built-in lists of Indian names and places.

Kept in the repo instead of using Faker so the generator has no extra
dependency and stays byte-for-byte reproducible across library versions.
None of these combine into real people: names, PANs, phones and accounts are
random.
"""

FIRST_NAMES = [
    "Aarav", "Aditi", "Akash", "Amit", "Ananya", "Anil", "Anita", "Arjun", "Asha", "Deepak",
    "Divya", "Gaurav", "Geeta", "Harish", "Isha", "Jyoti", "Karan", "Kavita", "Kiran", "Lakshmi",
    "Manish", "Meena", "Mohan", "Neha", "Nikhil", "Pooja", "Pradeep", "Priya", "Rahul", "Rajesh",
    "Ramesh", "Rekha", "Rohit", "Sachin", "Sandeep", "Sanjay", "Sarita", "Shreya", "Sneha", "Sunil",
    "Sunita", "Suresh", "Swati", "Tarun", "Uma", "Varun", "Vijay", "Vinod", "Yamini", "Zoya",
    "Bhavana", "Chetan", "Farhan", "Imran", "Jaya", "Kishore", "Lalitha", "Madhavi", "Naveen", "Om",
    "Padma", "Raghav", "Salma", "Tanvi", "Usha", "Venkatesh", "Waseem", "Yusuf", "Gopal", "Hema",
]
LAST_NAMES = [
    "Sharma", "Verma", "Gupta", "Reddy", "Rao", "Patel", "Shah", "Iyer", "Nair", "Menon",
    "Singh", "Kumar", "Das", "Bose", "Banerjee", "Mukherjee", "Chatterjee", "Joshi", "Kulkarni", "Deshpande",
    "Pillai", "Naidu", "Choudhary", "Yadav", "Mishra", "Pandey", "Tiwari", "Agarwal", "Jain", "Mehta",
    "Khan", "Ansari", "Sheikh", "Fernandes", "D'Souza", "Gowda", "Hegde", "Shetty", "Patil", "Pawar",
    "Thakur", "Saxena", "Srivastava", "Bhat", "Kamath", "Varma", "Chauhan", "Rathore", "Sinha", "Prasad",
]
STREETS = [
    "MG Road", "Station Road", "Gandhi Nagar", "Nehru Street", "Lake View Road", "Temple Street",
    "Market Road", "Park Avenue", "Church Road", "College Road", "Ring Road", "Main Bazaar",
    "Hill Road", "Old Town Road", "Canal Road", "Industrial Area", "Ashok Nagar", "Shivaji Nagar",
]
# (state, city, 3-digit PIN prefix)
PLACES = [
    ("Maharashtra", "Mumbai", "400"), ("Maharashtra", "Pune", "411"), ("Maharashtra", "Nagpur", "440"),
    ("Karnataka", "Bengaluru", "560"), ("Karnataka", "Mysuru", "570"), ("Telangana", "Hyderabad", "500"),
    ("Andhra Pradesh", "Vijayawada", "520"), ("Tamil Nadu", "Chennai", "600"), ("Tamil Nadu", "Coimbatore", "641"),
    ("Kerala", "Kochi", "682"), ("Gujarat", "Ahmedabad", "380"), ("Gujarat", "Surat", "395"),
    ("Rajasthan", "Jaipur", "302"), ("Uttar Pradesh", "Lucknow", "226"), ("Uttar Pradesh", "Kanpur", "208"),
    ("West Bengal", "Kolkata", "700"), ("Bihar", "Patna", "800"), ("Madhya Pradesh", "Indore", "452"),
    ("Odisha", "Bhubaneswar", "751"), ("Punjab", "Ludhiana", "141"),
]
EMPLOYERS = [
    "Infra Builders Pvt Ltd", "Sunrise Textiles", "Metro Logistics", "Bharat Agro Foods", "Coastal Fisheries",
    "Prime Healthcare", "Vidya Public School", "City Transport Co", "Green Energy Ltd", "Self-employed",
    "Kisan Traders", "Global IT Services", "Royal Hotels", "National Steel Works", "Apex Pharma",
]
DEALER_WORDS = ["Motors", "Automobiles", "Wheels", "Auto World", "Motor Sales", "Vehicles"]
BANKS = ["HDFC", "ICIC", "SBIN", "UTIB", "KKBK", "PUNB", "BARB", "CNRB"]

# Staff and related parties use a separate first-name pool so they never
# collide by name with customers in clean data.
STAFF_FIRST_NAMES = [
    "Abhay", "Bharat", "Charu", "Devika", "Eshan", "Falguni", "Girish", "Hiral", "Indrajit", "Jagdish",
    "Ketan", "Lavanya", "Mrinal", "Nandini", "Ojas", "Parag", "Qadir", "Rupali", "Shalini", "Tejas",
    "Urvashi", "Vaibhav", "Yogesh", "Zubin",
]
