import sys

def main():
    print("========================================")
    print("        Welcome to HydraFS")
    print("========================================")
    print("Select a module to start:")
    print("1. NameNode (Centralized Metadata Server)")
    print("2. DataNode (Storage Server)")
    print("3. Client (Rich Command Line Interface)")
    print("========================================")
    
    choice = input("Enter choice (1/2/3): ").strip()
    
    if choice == '1':
        from namenode import start_namenode
        start_namenode()
    elif choice == '2':
        from datanode import start_datanode
        start_datanode()
    elif choice == '3':
        from client import start_client
        start_client()
    else:
        print("Invalid choice. Exiting.")
        sys.exit(1)

if __name__ == "__main__":
    main()
