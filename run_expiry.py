from app.services.expiry import expire_reservations

if __name__ == "__main__":
    count = expire_reservations()
    print(f"Expiry worker completed. Expired reservations: {count}")
