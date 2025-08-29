# 🧭 Plan Takeoff Agent - Streamlit Review Console

A powerful Streamlit application for reviewing and analyzing construction plan takeoffs with high-resolution image viewing, GPT analysis, and PDF processing.

## ✨ Features

- **High-Resolution Image Viewing**: View plan images at full pixel resolution
- **Interactive Zoom/Pan**: Zoom into text and measurements with interactive controls
- **PDF Processing**: Upload PDF plans and extract tables using pdfplumber
- **GPT Analysis**: AI-powered takeoff analysis using OpenAI GPT-4
- **File Management**: Organize plans by ID with automatic folder creation
- **Export Options**: Save results as JSON and CSV files
- **Review Console**: Edit quantities, units, and confidence scores

## 🚀 Quick Start

### Prerequisites
- Python 3.8 or higher
- OpenAI API key (for GPT analysis)

### Installation

1. **Clone the repository:**
```bash
git clone https://github.com/YOUR_USERNAME/plan-takeoff-agent.git
cd plan-takeoff-agent
```

2. **Create a virtual environment:**
```bash
python -m venv venv
```

3. **Activate the virtual environment:**
```bash
# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate
```

4. **Install dependencies:**
```bash
pip install -r requirements.txt
```

5. **Set up your OpenAI API key:**
```bash
# Create a .env file in the project root
echo "OPENAI_API_KEY=your_actual_api_key_here" > .env
```

6. **Run the application:**
```bash
streamlit run app.py
```

The app will open in your browser at `http://localhost:8501`

## 📁 Project Structure

```
plan-takeoff-agent/
├── app.py                 # Main Streamlit application
├── requirements.txt       # Python dependencies
├── README.md             # This file
├── .env                  # Environment variables (create this)
├── data/
│   ├── plans/           # Uploaded PDFs and PNGs
│   └── parsed_tables/   # Extracted table data
├── output/              # Generated JSON and CSV files
├── memory/              # Training examples
└── rulepacks/           # Universal taxonomy and rules
```

## 🔧 Configuration

### Environment Variables
Create a `.env` file in the project root:
```env
OPENAI_API_KEY=your_openai_api_key_here
```

### OpenAI API Key
1. Sign up at [openai.com](https://openai.com)
2. Get your API key from the dashboard
3. Add it to your `.env` file

## 📖 Usage

### 1. Upload Files
- **PDF Plan**: Upload your main construction plan PDF
- **PNG Images**: Upload one or more PNG images of plan pages

### 2. Process Plan
- Click "Process Plan" to run the analysis pipeline
- The system will extract tables from PDF and analyze PNGs with GPT

### 3. Review Results
- View high-resolution images with zoom/pan controls
- Edit takeoff quantities and confidence scores
- Add new items manually

### 4. Export
- Save results as JSON and CSV files
- Export to `/output/` directory

## 🎯 View Modes

- **Full Quality**: Native pixel resolution (best for reading text)
- **Optimized**: Balanced viewing at 800px width
- **Thumbnail**: Quick overview at 400px width
- **Zoom/Pan**: Interactive zooming (if streamlit-image-zoom is installed)

## 🔍 Troubleshooting

### Common Issues

1. **"No module named 'streamlit'"**
   - Make sure you're in the virtual environment
   - Run `pip install -r requirements.txt`

2. **OpenAI API errors**
   - Check your `.env` file has the correct API key
   - Verify your OpenAI account has credits

3. **Image viewing issues**
   - Ensure PNG files are valid image files
   - Check file permissions

### Performance Tips

- Use PNG images under 10MB for best performance
- Process plans in batches for large projects
- Close unused browser tabs to free memory

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

If you encounter issues:
1. Check the troubleshooting section above
2. Search existing GitHub issues
3. Create a new issue with detailed error information

## 🔗 Links

- [Streamlit Documentation](https://docs.streamlit.io/)
- [OpenAI API Documentation](https://platform.openai.com/docs)
- [PDFPlumber Documentation](https://github.com/jsvine/pdfplumber)

---

**Happy Takeoff Reviewing! 🏗️📐**

